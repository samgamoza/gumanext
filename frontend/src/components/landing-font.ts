import { Bricolage_Grotesque } from "next/font/google";

/** Display face for the public landing page only; the portal and admin keep the system stack. */
export const display = Bricolage_Grotesque({
  subsets: ["latin"],
  axes: ["wdth"], // the hero sign squeezes its letters to fill the board
  variable: "--font-bricolage",
  display: "swap",
});
