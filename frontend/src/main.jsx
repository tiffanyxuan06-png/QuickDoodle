import { createRoot } from "react-dom/client";

import App from "./App";
import "./styles/style.css";
import "./styles/studio.css";
import "./styles/hub.css";

const root = document.getElementById("root");
createRoot(root).render(<App categories={JSON.parse(root.dataset.categories)} />);
