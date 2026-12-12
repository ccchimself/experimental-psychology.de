// Loads ONNX Runtime Web (WASM build) as a module and hands it to site.js.
import * as ort from "./ort.wasm.bundle.min.js";
window.cccOrt = ort;
window.dispatchEvent(new Event("ccc-ort"));
