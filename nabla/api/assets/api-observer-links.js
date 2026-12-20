// Les deux observateurs se complètent : TrueNAS voit le LAN, FastAPI Cloud voit l'extérieur.
// Une section indisponible sur l'un renvoie vers la même section de l'autre.
export const LAN_OPERATOR_URL =
  "https://fastapi-sample.albandrieu.com/api?operator=1&ui_full=1&health=down";
export const CLOUD_OPERATOR_URL =
  "https://fastapi-sample.fastapicloud.dev/api?operator=1&ui_full=1";

export function observerLink(url, anchor, label) {
  const link = document.createElement("a");
  link.href = `${url}#${anchor}`;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.className = "observer-cross-link";
  link.textContent = `${label} ↗`;
  return link;
}
