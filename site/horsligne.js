// « Télécharger mon département » : ce qu'il faut à la carte pour marcher sans réseau en forêt, gardé
// dans le navigateur à la demande de l'utilisateur. Les données du jour, les zones (et les cases de
// 50 m, toujours chiffrées, avec la carte fine), les communes, et le plan IGN du département (Licence
// Ouverte). Les images du plan sont recompressées : 13 Ko au lieu de 100. Un seul département à la fois.
// sw.js sert cette copie quand le réseau manque.
//
// Les calculs (quelles images, quels blocs) sont sans DOM : tests/test_horsligne_js.py.

export const PACK = "champi-hors-ligne-1-pack";        // sw.VERSION + « -pack » (test)
export const FOND = `${PACK}-fond`;
const CLE = "champi-hors-ligne";                        // déclarée dans a-propos.html
const R = 6378137;
const MONDE = 2 * Math.PI * R;
const ZOOMS = { simple: 13, fin: 14 };                  // le zoom le plus détaillé gardé
const ZOOM_MIN = 6;
const OCTETS_IMAGE = 95e3;                              // une image du plan à télécharger, en moyenne
const EN_MEME_TEMPS = 4;

export const wmts = (couche, format, style = "normal", jeu = "PM") =>
  `https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=${style}` +
  `&TILEMATRIXSET=${jeu}&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&LAYER=${couche}&FORMAT=${format}`;
export const PLAN = wmts("GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "image/png");
export const urlPlan = ({ z, x, y }) => PLAN.replace("{z}", z).replace("{x}", x).replace("{y}", y);

// Le contour d'un département (data/contours_fins/<code>.json : « Mx yl dx dy … z… », en unités de
// `unite` m Mercator depuis l'origine), en anneaux de points Mercator.
export function anneaux({ origine, unite, trace }) {
  const [x0, y1] = origine;
  return trace.split("M").filter(Boolean).map((sous) => {
    const n = sous.match(/-?\d+/g).map(Number);
    let u = n[0], v = n[1];
    const points = [[x0 + u * unite, y1 - v * unite]];
    for (let i = 2; i + 1 < n.length; i += 2) {
      u += n[i]; v += n[i + 1];
      points.push([x0 + u * unite, y1 - v * unite]);
    }
    return points;
  });
}

function dedans(polys, x, y) {          // parité des traversées : les trous et les îles comptent juste
  let dans = false;
  for (const p of polys) {
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
      const [xi, yi] = p[i], [xj, yj] = p[j];
      if ((yi > y) !== (yj > y) && x < xi + (y - yi) / (yj - yi) * (xj - xi)) dans = !dans;
    }
  }
  return dans;
}

// Les carrés de côté `cote` (m Mercator, calés sur l'origine) qui touchent le département : ceux que
// son bord traverse (points relevés tous les quarts de côté), et ceux dont le centre est dedans.
export function carres(polys, cote) {
  const vus = new Set();
  const noter = (x, y) => vus.add(`${Math.floor(x / cote)},${Math.floor(y / cote)}`);
  let xMin = Infinity, xMax = -Infinity, yMin = Infinity, yMax = -Infinity;
  for (const p of polys) {
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
      const [ax, ay] = p[j], [bx, by] = p[i];
      const pas = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / (cote / 4)));
      for (let k = 1; k <= pas; k++) noter(ax + (bx - ax) * k / pas, ay + (by - ay) * k / pas);
      xMin = Math.min(xMin, bx); xMax = Math.max(xMax, bx); yMin = Math.min(yMin, by); yMax = Math.max(yMax, by);
    }
  }
  for (let ix = Math.floor(xMin / cote); ix <= Math.floor(xMax / cote); ix++) {
    for (let iy = Math.floor(yMin / cote); iy <= Math.floor(yMax / cote); iy++) {
      if (!vus.has(`${ix},${iy}`) && dedans(polys, (ix + 0.5) * cote, (iy + 0.5) * cote)) vus.add(`${ix},${iy}`);
    }
  }
  return [...vus].map((c) => c.split(",").map(Number));
}

// Les images du plan à garder, du zoom large au plus détaillé.
export function images(polys, zMax) {
  const liste = [];
  for (let z = ZOOM_MIN; z <= zMax; z++) {
    const n = 2 ** z, cote = MONDE / n;
    // Les images se comptent d'ouest en est, et du nord au sud.
    for (const [ix, iy] of carres(polys, cote)) liste.push({ z, x: ix + n / 2, y: n / 2 - 1 - iy });
  }
  return liste;
}

// Les fichiers du site pour ce département. `fine` : la carte fine est ouverte sur cet appareil.
export function fichiers(carte, polys, code, fine) {
  const presents = new Set(carte.blocs.liste);
  const blocs = carres(polys, carte.blocs.cote).map(([x, y]) => `${x}_${y}`).filter((b) => presents.has(b));
  const jours = carte.jours.map((_, k) => k);
  const especes = carte.especes.map((e) => e.code);
  const liste = ["data/carte.json", "data/especes.json", "data/departements_carte.json",
    "data/contours_fins/frontieres.json", `data/contours_fins/${code}.json`, `data/resumes/${code}.json`,
    "habitat/communes.json", "habitat/blocs.json",
    ...especes.flatMap((e) => [`img/especes/${e}.svg`, `img/especes/${e}.jpg`])];
  for (const k of jours) {
    liste.push(`data/vue/${k}.png`);
    if (carte.vue_fine) liste.push(`data/vue_fine/${k}.png`);
    for (const e of especes) liste.push(`data/apercu/${e}_${k}.png`);
    for (const e of carte.especes) if (e.milieu === "pre") liste.push(`data/communes/${e.code}_${k}.png`);
  }
  for (const b of blocs) {
    liste.push(`data/meteo/${b}.bin`, `habitat/blocs/${b}_c.png`);
    if (carte.zones) liste.push(`data/zones/${b}.png`);
    if (!carte.fine) liste.push(...["a", "b", "d"].map((l) => `habitat/blocs/${b}_${l}.png`));
    else if (fine) liste.push(...["a", "b", "d"].map((l) => `habitat/fin/${carte.fine.id}/${b}_${l}.bin`));
  }
  return liste;
}

export function lireEtat() {
  try { return JSON.parse(localStorage.getItem(CLE) || "null"); } catch { return null; }
}
function ecrireEtat(e) {
  try {
    if (e) localStorage.setItem(CLE, JSON.stringify(e));
    else localStorage.removeItem(CLE);
  } catch { /* navigation privée */ }
}

async function enFile(liste, travail, signal) {
  let suivant = 0;
  const ouvrier = async () => {
    while (suivant < liste.length) {
      signal?.throwIfAborted();
      await travail(liste[suivant++]);
    }
  };
  await Promise.all(Array.from({ length: EN_MEME_TEMPS }, ouvrier));
}

// Un fichier, avec de nouveaux essais : un réseau qui hoquette, ou l'IGN qui demande d'attendre (429).
// « x-champi-pack » : sw.js laisse passer, pour ne jamais recevoir sa propre vieille copie.
async function prendre(url, signal) {
  const memeSite = !url.startsWith("https:");
  for (const attente of [1000, 6000, null]) {
    try {
      const r = await fetch(url, { signal, ...(memeSite ? { headers: { "x-champi-pack": "1" }, cache: "no-cache" } : {}) });
      if (r.ok) return r;
      if (r.status === 404) return null;
      if (attente === null) throw new Error(`${url} : ${r.status}`);
    } catch (err) {
      if (attente === null || signal?.aborted) throw err;
    }
    await new Promise((fin) => setTimeout(fin, attente));
  }
}

// Une image du plan recompressée en JPEG (le plan est grisé à l'écran : la perte ne se voit guère).
async function alleger(reponse) {
  const bmp = await createImageBitmap(await reponse.blob());
  const c = Object.assign(document.createElement("canvas"), { width: bmp.width, height: bmp.height });
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(bmp, 0, 0);
  bmp.close();
  const blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.72));
  return new Response(blob, { headers: { "content-type": "image/jpeg" } });
}

// Range les fichiers du site : reçus d'abord tous (jamais un mélange de deux jours), puis écrits. Les
// copies plus anciennes des mêmes adresses, faites au fil de la navigation, sont retirées : sinon sw.js
// les servirait avant.
async function rangerFichiers(liste, signal, avance) {
  const recus = [];
  await enFile(liste, async (chemin) => {
    const url = new URL(chemin, document.baseURI).href;
    const r = await prendre(url, signal);
    if (r) recus.push([url, new Response(await r.blob(), { headers: r.headers })]);
    avance();
  }, signal);
  const pack = await caches.open(PACK);
  const autres = await Promise.all((await caches.keys())
    .filter((k) => k !== PACK && k !== FOND && k.startsWith("champi-hors-ligne-")).map((k) => caches.open(k)));
  for (const [url, r] of recus) {
    await pack.put(url, r);
    await Promise.all(autres.map((c) => c.delete(url)));
  }
  const voulus = new Set(recus.map(([url]) => url));
  await Promise.all((await pack.keys()).filter((q) => !voulus.has(q.url)).map((q) => pack.delete(q)));
}

async function supprimer() {
  ecrireEtat(null);
  await Promise.all([caches.delete(PACK), caches.delete(FOND)]);
}

/**
 * carte : data/carte.json ; departements : par code ; choisi() : le département affiché ;
 * fineOuverte() : la carte fine est-elle déverrouillée.
 */
export function installerHorsLigne({ carte, departements, choisi, fineOuverte }) {
  const $ = (id) => document.getElementById(id);
  if (!("caches" in window) || !("serviceWorker" in navigator)) { $("horsligne").hidden = true; return; }
  const liste = $("horsligne-departement"), detail = $("horsligne-detail");
  const bouton = $("horsligne-telecharger"), retirer = $("horsligne-supprimer"), arreter = $("horsligne-arreter");
  const message = (t) => { $("horsligne-message").textContent = t; };
  let enCours = null;

  const tri = Object.values(departements).filter((d) => d.centre)
    .sort((a, b) => a.code.replace(/^2([AB])$/, "20$1").localeCompare(b.code.replace(/^2([AB])$/, "20$1")));
  for (const d of tri) liste.append(Object.assign(document.createElement("option"), { value: d.code, textContent: `${d.code} – ${d.nom}` }));

  const contour = async (code) => anneaux(await (await fetch(`data/contours_fins/${code}.json`)).json());
  const dateCourte = (iso) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
  const mo = (octets) => `${Math.max(10, Math.round(octets / 1e7) * 10)} Mo`;

  async function estimer() {
    const code = liste.value;
    try {
      const polys = await contour(code);
      if (code !== liste.value) return;
      const n = images(polys, detail.checked ? ZOOMS.fin : ZOOMS.simple).length;
      $("horsligne-taille").textContent = `Environ ${mo(n * OCTETS_IMAGE + 2.5e7)} à télécharger : en Wi-Fi de préférence.`;
    } catch (err) {
      console.error(err);
      $("horsligne-taille").textContent = "";
    }
  }

  function afficher() {
    const e = lireEtat();
    $("horsligne-etat").textContent = e
      ? `Sur ce téléphone : ${e.nom}, avec les données du ${dateCourte(e.genere)}. Elles se mettent à jour à ` +
        "chaque ouverture avec du réseau (environ 20 Mo, une fois par jour)."
      : "Rien de téléchargé. Sans cela, seul ce que vous avez déjà affiché s'ouvre sans réseau, sans plan.";
    retirer.hidden = !e || Boolean(enCours);
    arreter.hidden = !enCours;
    bouton.disabled = liste.disabled = detail.disabled = Boolean(enCours);
  }

  async function telecharger() {
    const code = liste.value, zMax = detail.checked ? ZOOMS.fin : ZOOMS.simple;
    const d = departements[code];
    enCours = new AbortController();
    afficher();
    try {
      await navigator.storage?.persist?.();
      await navigator.serviceWorker.ready;
      const polys = await contour(code);
      const plan = images(polys, zMax), autres = fichiers(carte, polys, code, fineOuverte());
      const total = plan.length + autres.length;
      let fait = 0;
      const avance = () => {
        if (++fait % 10 === 0 || fait === total) message(`Téléchargement : ${Math.round(fait / total * 100)} %. Gardez la page ouverte.`);
      };
      // Rien de ce qui est déjà là n'est retiré avant que tout soit arrivé : un essai en forêt, sans
      // réseau, ne doit pas effacer la copie qu'on a.
      const fond = await caches.open(FOND);
      await enFile(plan, async (t) => {
        const url = urlPlan(t);
        const r = await prendre(url, enCours.signal);
        if (r) await fond.put(url, await alleger(r));
        avance();
      }, enCours.signal);
      await rangerFichiers(autres, enCours.signal, avance);
      const voulues = new Set(plan.map(urlPlan));
      await Promise.all((await fond.keys()).filter((q) => !voulues.has(q.url)).map((q) => fond.delete(q)));
      ecrireEtat({ code, nom: d.nom, zoom: zMax, genere: carte.genere_le, fine: fineOuverte() });
      message(`${d.nom} est sur ce téléphone.`);
    } catch (err) {
      const arret = enCours.signal.aborted;
      if (!lireEtat()) await supprimer();
      if (!arret) console.error(err);
      message(arret ? "Téléchargement arrêté." : err.name === "QuotaExceededError"
        ? "Pas assez de place sur ce téléphone." : "Le téléchargement a échoué : vérifiez la connexion et recommencez.");
    } finally {
      enCours = null;
      afficher();
    }
  }

  // À l'ouverture avec du réseau, une copie plus ancienne que la carte en ligne est refaite (les données
  // seulement : le plan ne change guère).
  async function rafraichir() {
    const e = lireEtat();
    if (!e) return;
    if (!(await caches.has(PACK))) { ecrireEtat(null); afficher(); return; }   // le navigateur a fait de la place
    if (e.genere === carte.genere_le && e.fine === fineOuverte()) return;
    const polys = await contour(e.code);
    await rangerFichiers(fichiers(carte, polys, e.code, fineOuverte()), undefined, () => {});
    ecrireEtat({ ...e, genere: carte.genere_le, fine: fineOuverte() });
    afficher();
  }

  liste.addEventListener("change", estimer);
  detail.addEventListener("change", estimer);
  bouton.addEventListener("click", telecharger);
  arreter.addEventListener("click", () => enCours?.abort());
  retirer.addEventListener("click", async () => {
    await supprimer();
    message("");
    afficher();
  });
  // Le département proposé suit celui de la carte, tant qu'on n'a pas choisi ici.
  let choisiIci = false;
  liste.addEventListener("change", () => { choisiIci = true; });
  const proposer = () => {
    const c = choisiIci ? liste.value : (choisi() ?? lireEtat()?.code ?? liste.value);
    if (c && c !== liste.value) liste.value = c;
    estimer();
  };
  for (const ev of ["click", "focus"]) $("tab-outils").addEventListener(ev, proposer);    // focus : aux flèches du clavier
  afficher();
  rafraichir().catch((err) => console.error(err));
}
