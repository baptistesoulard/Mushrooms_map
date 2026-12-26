// L'appli hors ligne : la carte (carte/) s'ouvre sans réseau en forêt, avec les données du dernier
// passage en ligne. Au fil de la navigation, seuls les fichiers du site sont gardés (ni les fonds IGN,
// ni GitHub) ; un département se télécharge en entier, plan compris, à la demande (horsligne.js). Vider
// les données du site efface tout (déclaré dans a-propos.html).
//
// - le site et les données du jour (data/, pages) : le réseau d'abord, la copie s'il manque
//   (au-delà de 5 s, la copie, pour ne pas attendre un réseau qui traîne en forêt). Le réseau est
//   interrogé sans le cache HTTP du navigateur (« no-cache » : il revalide, 304 si rien n'a changé) :
//   GitHub Pages permet de garder 10 minutes, et une publication restait invisible, ou à moitié
//   (nouveau carte.js, anciennes données), pendant ce temps (vu le 2026-11-07) ;
// - l'habitat (habitat/) : la copie d'abord, il ne change qu'avec une reconstruction.
//   Changer le format des blocs (france.FORMAT) = incrémenter VERSION, sinon les copies restent.
const VERSION = "champi-hors-ligne-1";
const COQUILLE = ["carte/", "./", "carte.js", "modele.js", "partage.js", "itineraire.js", "ici.js", "feuille.js", "fin.js", "guide.js", "carnet.js", "horsligne.js", "pages.js", "compteur.js", "style.css",
  "favicon.svg", "vendor/leaflet/leaflet.js", "vendor/leaflet/leaflet.css", "manifest.webmanifest",
  "icone-192.png", "avant-de-partir.html", "a-propos.html"];
const LIMITES = { coquille: 100, donnees: 400, habitat: 600 };   // entrées gardées par cache
const DELAI_MS = 5000;
// Le département téléchargé (horsligne.js) : ses fichiers, et les images de son plan.
const PACK = `${VERSION}-pack`;
const FOND = `${PACK}-fond`;

self.addEventListener("install", (ev) => {
  ev.waitUntil(caches.open(`${VERSION}-coquille`).then((c) => c.addAll(COQUILLE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(caches.keys()
    .then((cles) => Promise.all(cles.filter((k) => !k.startsWith(`${VERSION}-`)).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (ev) => {
  const url = new URL(ev.request.url);
  if (ev.request.method !== "GET") return;
  if (url.host === "data.geopf.fr") { ev.respondWith(plan(ev.request)); return; }
  if (url.origin !== self.location.origin || ev.request.headers.has("x-champi-pack")) return;   // le réseau seul
  const chemin = url.pathname.slice(new URL(self.registration.scope).pathname.length);
  if (chemin.startsWith("habitat/")) ev.respondWith(dabordCopie(ev.request, "habitat"));
  else ev.respondWith(dabordReseau(ev.request, chemin.startsWith("data/") ? "donnees" : "coquille"));
});

async function dabordReseau(requete, nom) {
  const cache = await caches.open(`${VERSION}-${nom}`);
  // Une page ouverte par un lien (?departement=85…) retombe sur la copie de la page nue.
  const copie = await cache.match(requete, { ignoreSearch: requete.mode === "navigate" })
    ?? await caches.match(requete, { cacheName: PACK });
  try {
    const frais = () => fetch(requete, { cache: "no-cache" });
    const reponse = await (copie ? avecDelai(frais(), DELAI_MS) : frais());
    if (reponse.ok) garder(cache, nom, requete, reponse.clone());
    return reponse;
  } catch (err) {
    if (copie) return copie;
    throw err;
  }
}

async function dabordCopie(requete, nom) {
  const cache = await caches.open(`${VERSION}-${nom}`);
  const copie = await cache.match(requete) ?? await caches.match(requete, { cacheName: PACK });
  if (copie) return copie;
  const reponse = await fetch(requete);
  if (reponse.ok) garder(cache, nom, requete, reponse.clone());
  return reponse;
}

// Le plan IGN : l'image téléchargée d'abord ; sinon le réseau ; sans réseau, de plus près que ce qui a
// été gardé, un morceau agrandi de l'image gardée. Rien n'est ajouté ici au fil de la navigation.
async function plan(requete) {
  const copie = await caches.match(requete.url, { cacheName: FOND });
  if (copie) return copie;
  try {
    return await fetch(requete);
  } catch (err) {
    const morceau = await agrandi(requete.url);
    if (morceau) return morceau;
    throw err;
  }
}

async function agrandi(adresse) {
  const nombre = (nom) => Number(new URL(adresse).searchParams.get(nom));
  const z = nombre("TILEMATRIX"), x = nombre("TILECOL"), y = nombre("TILEROW");
  for (let d = 1; d <= 4 && d <= z; d++) {
    const parent = adresse.replace(`TILEMATRIX=${z}&`, `TILEMATRIX=${z - d}&`)
      .replace(`TILEROW=${y}&`, `TILEROW=${y >> d}&`).replace(`TILECOL=${x}&`, `TILECOL=${x >> d}&`);
    const copie = await caches.match(parent, { cacheName: FOND });
    if (!copie) continue;
    const image = await createImageBitmap(await copie.blob());
    const cote = image.width >> d, masque = (1 << d) - 1;
    const c = new OffscreenCanvas(image.width, image.height);
    c.getContext("2d").drawImage(image, (x & masque) * cote, (y & masque) * cote, cote, cote,
      0, 0, c.width, c.height);
    return new Response(await c.convertToBlob({ type: "image/jpeg" }), { headers: { "content-type": "image/jpeg" } });
  }
  return null;
}

async function garder(cache, nom, requete, reponse) {
  await cache.put(requete, reponse);
  const cles = await cache.keys();                 // dans l'ordre d'arrivée : les plus anciennes d'abord
  for (const k of cles.slice(0, Math.max(0, cles.length - LIMITES[nom]))) await cache.delete(k);
}

function avecDelai(promesse, ms) {
  return Promise.race([promesse, new Promise((_, refus) => setTimeout(() => refus(new Error("délai")), ms))]);
}
