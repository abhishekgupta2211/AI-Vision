import type { Metadata } from "next";
import { AiSettings } from "./ai-settings";

export const metadata: Metadata = { title: "AI detection" };

export default async function CameraAiPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AiSettings cameraId={id} />;
}
