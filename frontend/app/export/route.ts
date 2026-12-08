import { getPortable } from "../catalog";
import { selectionFrom, selectionParams } from "../workspace";

export async function GET(request: Request) {
  const selection = selectionFrom(new URL(request.url).searchParams);
  if (!selection) return Response.json({detail: "Choose valid, distinct catalog records."}, {status: 422});
  const data = await getPortable(selectionParams(selection));
  if (!data) return Response.json({detail: "The local catalog is unavailable."}, {status: 503});
  return new Response(JSON.stringify(data, null, 2) + "\n", {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Content-Disposition": `attachment; filename="datafinder-${data.kind}-v1.json"`,
      "Cache-Control": "no-store",
    },
  });
}
