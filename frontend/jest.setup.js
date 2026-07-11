// Adds custom DOM matchers (toBeInTheDocument, toHaveClass, ...) to expect.
require("@testing-library/jest-dom");

// jsdom does not implement Element.scrollTo; ChatPanel calls it in an effect.
if (!Element.prototype.scrollTo) {
  Element.prototype.scrollTo = () => {};
}
