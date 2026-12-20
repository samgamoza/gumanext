import { Bricolage_Grotesque } from "next/font/google";

/** Display face for the public landing page only; the portal and admin keep the system stack. */
export const display = Bricolage_Grotesque({
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
  variable: "--font-bricolage",
  display: "swap",
});
