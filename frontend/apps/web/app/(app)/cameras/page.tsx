import type { Metadata } from "next";
import { CamerasList } from "./cameras-list";

export const metadata: Metadata = { title: "Cameras" };

export default function CamerasPage() {
  return <CamerasList />;
}
