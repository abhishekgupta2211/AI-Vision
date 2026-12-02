// WHEP session resource on this origin (trickle ICE and teardown), proxied to the media server (see lib/media-proxy.ts).
import { forwardWhep, whepOptions } from "@/lib/media-proxy";

export const dynamic = "force-dynamic";

interface Context {
  params: Promise<{ path: string; session: string }>;
}

export async function PATCH(request: Request, { params }: Context): Promise<Response> {
  const { path, session } = await params;
  return forwardWhep(request, path, session);
}

export async function DELETE(request: Request, { params }: Context): Promise<Response> {
  const { path, session } = await params;
  return forwardWhep(request, path, session);
}

export function OPTIONS(): Response {
  return whepOptions("OPTIONS, PATCH, DELETE");
}
