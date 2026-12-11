export function setTextIfChanged(element, text) {
  if (element.textContent !== text) element.textContent = text;
}
