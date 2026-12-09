import { requestPortable } from "../catalog";
import { selectionFrom, selectionParams } from "../workspace";

export async function GET(request: Request) {
  const selection = selectionFrom(new URL(request.url).searchParams);
  if (!selection) return Response.json({detail: "Choose valid, distinct catalog records."}, {status: 422});
  const result = await requestPortable(selectionParams(selection));
  if (!result.ok) {
    const detail = result.status === 422 ? "Choose valid, distinct catalog records."
      : result.status === 429 ? "Too many export requests. Wait a moment and retry."
      : "The export is temporarily unavailable. Try again in a moment.";
    return Response.json({detail}, {status: result.status, headers: {"Cache-Control": "no-store"}});
  }
  const {data} = result;
  return new Response(JSON.stringify(data, null, 2) + "\n", {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Content-Disposition": `attachment; filename="datafinder-${data.kind}-v1.json"`,
      "Cache-Control": "no-store",
    },
  });
}
