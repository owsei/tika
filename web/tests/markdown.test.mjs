import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { renderMarkdown } from "../markdown.mjs";

function render(markdown) {
  const dom = new JSDOM("");
  const container = dom.window.document.createElement("div");
  container.append(renderMarkdown(markdown, dom.window));
  return { dom, container };
}

test("convierte titulos, enfasis, listas, citas, enlaces y tablas Markdown", () => {
  const { dom, container } = render([
    "# Respuesta documental", "", "**Importante** y *destacado*.", "",
    "- Tika", "- Docling", "", "1. Extraer", "2. Consultar", "",
    "> Una cita", "", "[Referencia](https://example.com/documento)", "",
    "| Motor | Uso |", "| --- | --- |", "| Tika | Texto |",
  ].join("\n"));
  try {
    assert.equal(container.querySelector("h1").textContent, "Respuesta documental");
    assert.equal(container.querySelector("strong").textContent, "Importante");
    assert.equal(container.querySelector("em").textContent, "destacado");
    assert.equal(container.querySelectorAll("ul li").length, 2);
    assert.equal(container.querySelectorAll("ol li").length, 2);
    assert.match(container.querySelector("blockquote").textContent, /Una cita/);
    assert.equal(container.querySelector("a").getAttribute("href"), "https://example.com/documento");
    assert.equal(container.querySelector("tbody td").textContent, "Tika");
  } finally {
    dom.window.close();
  }
});

test("conserva codigo literal sin convertirlo en HTML ejecutable", () => {
  const { dom, container } = render('Codigo `<script>alert(1)</script>`.\n\n```html\n<img src=x onerror=alert(1)>\n  texto indentado\n```');
  try {
    assert.equal(container.querySelector("p code").textContent, "<script>alert(1)</script>");
    assert.equal(container.querySelector("pre code").textContent, "<img src=x onerror=alert(1)>\n  texto indentado\n");
    assert.equal(container.querySelector("pre code").className, "language-html");
    assert.equal(container.querySelectorAll("script, img").length, 0);
  } finally {
    dom.window.close();
  }
});

test("elimina scripts, eventos, enlaces javascript y elementos activos", () => {
  const { dom, container } = render([
    '<script>alert(1)</script>',
    '<p onclick="alert(1)" style="color:red">Texto seguro</p>',
    '<a href="javascript:alert(1)">Enlace peligroso</a>',
    '<a href="jav&#x61;script:alert(1)">Enlace codificado</a>',
    '<iframe src="https://example.com"></iframe>',
    '<svg onload="alert(1)"></svg>',
    '<form><input name="document"></form>',
    '![Imagen externa](https://example.com/tracking.png)',
    '<img src=x onerror="alert(1)">',
  ].join("\n\n"));
  try {
    assert.match(container.textContent, /Texto seguro/);
    assert.equal(container.querySelectorAll("script, iframe, svg, form, input, img").length, 0);
    assert.equal(container.querySelectorAll("[onclick], [onerror], [onload], [style]").length, 0);
    assert.equal(container.querySelectorAll("a[href]").length, 0);
  } finally {
    dom.window.close();
  }
});
