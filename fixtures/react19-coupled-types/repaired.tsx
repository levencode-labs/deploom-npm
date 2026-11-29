import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";

function Badge(): React.JSX.Element {
  return <strong>DepLoom coupled types</strong>;
}

const markup = renderToStaticMarkup(<Badge />);
if (markup !== "<strong>DepLoom coupled types</strong>") {
  throw new Error("Unexpected SSR markup");
}
console.log(markup);
