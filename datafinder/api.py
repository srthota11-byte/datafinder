"""Local read-only FastAPI catalog."""

import os
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path as FilePath
from tempfile import NamedTemporaryFile
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import catalog
from .encoder import DEFAULT_PATH, MiniLM
from .portability import PortableExport, SelectionError, create_export, selected_records
from .profile_contract import ProfileList
from .profiles import profiles_for
from .schema import engine_for
from .source_ids import PATH_ID, valid_id


def create_app(engine=None, *, encoder=None):
    @asynccontextmanager
    async def lifespan(application):
        with ExitStack() as cleanup:
            if engine is None:
                connect_args = {}
                database_ca = os.environ.get("DATAFINDER_DATABASE_CA_PEM")
                if database_ca:
                    cert = cleanup.enter_context(
                        NamedTemporaryFile(mode="w", encoding="ascii", suffix=".pem")
                    )
                    cert.write(database_ca)
                    cert.flush()
                    connect_args["sslrootcert"] = cert.name
                application.state.engine = engine_for(connect_args=connect_args)
                cleanup.callback(application.state.engine.dispose)
            else:
                application.state.engine = engine
            application.state.encoder = encoder
            if encoder is None and os.environ.get("DATAFINDER_SEMANTIC") == "1":
                try:
                    model_dir = os.environ.get(
                        "DATAFINDER_MODEL_DIRECTORY", DEFAULT_PATH
                    )
                    application.state.encoder = MiniLM(FilePath(model_dir))
                except Exception:
                    # Lexical retrieval remains available without local artifacts.
                    application.state.encoder = None
            yield

    app = FastAPI(title="DataFinder Catalog", version="0.2.1", lifespan=lifespan)

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(_request, _error):
        return JSONResponse(
            status_code=503, content={"detail": "The catalog database is unavailable."}
        )

    @app.get("/health", response_model=catalog.Health)
    def health(request: Request):
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return catalog.Health(status="ok")

    @app.get("/v1/capabilities")
    def capabilities(request: Request):
        active = request.app.state.encoder
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            counts = catalog.source_counts(connection)
            enabled = active is not None and catalog.vectors_available(
                connection, active
            )
        return {
            "experimental_rankers": ["semantic", "hybrid"] if enabled else [],
            "source_counts": counts,
        }

    @app.get("/v1/datasets", response_model=catalog.SearchPage)
    def find(request: Request, params: Annotated[catalog.SearchParams, Query()]):
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            try:
                return catalog.search(
                    connection,
                    params,
                    encoder=request.app.state.encoder,
                    include_profile_availability=True,
                )
            except catalog.ExperimentalUnavailable as exc:
                raise HTTPException(503, str(exc)) from None

    @app.get("/v1/datasets/{source}/{source_id}", response_model=catalog.DatasetDetail)
    def lookup(
        request: Request,
        source: catalog.Source,
        source_id: Annotated[str, Path(pattern=PATH_ID)],
    ):
        if not valid_id(source, source_id):
            raise HTTPException(422, "Invalid provider record ID.")
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            result = catalog.detail(connection, source, source_id)
        if result is None:
            raise HTTPException(404, "Dataset unavailable.")
        return result

    @app.get("/v1/datasets/{source}/{source_id}/profiles", response_model=ProfileList)
    def read_profiles(
        request: Request,
        source: catalog.Source,
        source_id: Annotated[str, Path(pattern=PATH_ID)],
    ):
        if not valid_id(source, source_id):
            raise HTTPException(422, "Invalid provider record ID.")
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            result = profiles_for(connection, source, source_id)
        if result is None:
            raise HTTPException(404, "Dataset unavailable.")
        return result

    @app.get("/v1/portability", response_model=PortableExport)
    def export_portable(
        request: Request,
        left: Annotated[str, Query(min_length=1, max_length=75)],
        right: Annotated[str | None, Query(min_length=1, max_length=75)] = None,
        left_file: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
        right_file: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    ):
        try:
            choices = selected_records(left, right, left_file, right_file)
        except SelectionError as exc:
            raise HTTPException(422, str(exc)) from None
        with request.app.state.engine.connect() as connection:
            connection.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            return create_export(connection, choices)

    return app


app = create_app()
