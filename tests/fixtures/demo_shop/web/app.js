import { formatPrice } from "./util.js";

export function renderTotal(total) {
  document.getElementById("total").innerHTML = formatPrice(total);
}
