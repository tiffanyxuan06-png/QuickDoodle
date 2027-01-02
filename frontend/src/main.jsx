import { createRoot } from "react-dom/client";

import App from "./App";
import "./style.css";
import "./studio.css";
import "./hub.css";

const root = document.getElementById("root");
createRoot(root).render(<App categories={JSON.parse(root.dataset.categories)} />);
