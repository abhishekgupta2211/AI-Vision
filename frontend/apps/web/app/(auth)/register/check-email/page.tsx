import type { Metadata } from "next";
import { CheckEmail } from "./check-email";

export const metadata: Metadata = { title: "Check your email" };

export default function CheckEmailPage() {
  return <CheckEmail />;
}
