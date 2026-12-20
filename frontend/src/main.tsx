import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import "./styles.css";
import React from "react";
import { createRoot } from "react-dom/client";
import { ArenaApp } from "./app/ArenaApp";

createRoot(document.getElementById("root")!).render(<React.StrictMode><ArenaApp /></React.StrictMode>);
