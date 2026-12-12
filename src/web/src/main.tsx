import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/roboto/400.css";
import "@fontsource/roboto/500.css";
import "./md";
import "./theme/theme.css";
import { installTheme } from "./theme/theme";
import App from "./App";

installTheme();
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
