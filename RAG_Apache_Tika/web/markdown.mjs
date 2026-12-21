import { marked } from "marked";
import createDOMPurify from "dompurify";

export function renderMarkdown(markdown, browserWindow) {
  const purifier = createDOMPurify(browserWindow);
  return purifier.sanitize(marked.parse(markdown, { async: false, gfm: true }), {
    RETURN_DOM_FRAGMENT: true,
    ALLOWED_TAGS: [
      "p", "br", "strong", "em", "del", "s", "a", "blockquote",
      "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
      "pre", "code", "hr", "table", "thead", "tbody", "tr", "th", "td",
    ],
    ALLOWED_ATTR: ["href", "title", "class", "start", "align"],
  });
}
