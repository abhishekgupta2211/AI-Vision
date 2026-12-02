// WHEP offer endpoint on this origin, proxied to the media server (see lib/media-proxy.ts).
import { forwardWhep, whepOptions } from "@/lib/media-proxy";

export const dynamic = "force-dynamic";

interface Context {
  params: Promise<{ path: string }>;
}

export async function POST(request: Request, { params }: Context): Promise<Response> {
  const { path } = await params;
  return forwardWhep(request, path);
}

export function OPTIONS(): Response {
  return whepOptions("OPTIONS, POST");
}
