export async function GET() {
  try {
    const origin = process.env.DATAFINDER_API_ORIGIN ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/health", origin), {
      cache: "no-store", signal: AbortSignal.timeout(2000),
    });
    if (response.ok) return Response.json({ status: "ok" });
  } catch {
    // Keep internal connection details out of health responses.
  }
  return Response.json({ status: "unavailable" }, { status: 503 });
}
