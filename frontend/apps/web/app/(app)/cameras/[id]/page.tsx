import type { Metadata } from "next";
import { CameraDetail } from "./camera-detail";

export const metadata: Metadata = { title: "Camera" };

export default async function CameraPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CameraDetail cameraId={id} />;
}
