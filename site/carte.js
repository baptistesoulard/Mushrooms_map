// Carte de l'indice de pousse, France entière.
// Vue large (zoom < DETAIL) : l'aperçu national calculé chaque matin (pixels de 1,15 km).
// Vue rapprochée : le navigateur calcule lui-même l'indice, bloc par bloc (data/meteo/*.bin,
// modele.js) : par zones de 250 m pour tout le monde (data/zones/*.png, champi/zones.py), puis,
// de plus près (FIN), par cases de 50 m avec le mot de passe de la carte fine (habitat/fin/,
// déchiffré par fin.js).
import { installerCarnet } from "./carnet.js";
import { evenement } from "./compteur.js";
import { installerFeuille } from "./feuille.js";
import { cleDuLien, cleGardee, dechiffrer, deriver, garder, importer, lienAcces, lireLien, oublier } from "./fin.js";
import { installerGuide } from "./guide.js";
import { installerHorsLigne, PLAN, wmts } from "./horsligne.js";
import { niveau as niveauZone, partsZone } from "./ici.js";
import { liensItineraire } from "./itineraire.js";
import { datesSaison, evaluer, facteurHabitat, facteurSaison, indices, indicesTypiques, meteoTypique, partsHabitat,
  positionRelief, preparer } from "./modele.js";
import { partager } from "./partage.js";

const R = 6378137;
const MONDE = 2 * Math.PI * R;
const DETAIL = 11;                     // à partir de ce zoom, la vue rapprochée : une zone de 250 m ≈ 5 pixels
const FIN = 13;                        // … et dès ce zoom (arrondi), avec la carte fine, les cases de 50 m (≈ 4 pixels)
const SYNTHESE = 8;                    // en dessous, la vue France : le verdict par carrés de 9,2 km
const CARRES_FINS = 7;                 // … et dès ce zoom (jusqu'à SYNTHESE), par carrés de 4,6 km
const CARRES_GROS = 5;                 // … et jusqu'à ce zoom, par carrés de 18,4 km
const CONTOURS_JUSQUA = 11.5;          // les contours des départements (~2 km), en dessous de ce zoom
const CONTOURS_FINS = 9;               // dès ce zoom (arrondi), les contours fins (~250 m)…
const CONTOURS_FINS_JUSQUA = 13.5;     // … jusqu'à ce zoom
const VOILE_JUSQUA = 9;                // le voile sur l'étranger, jusqu'à ce zoom (arrondi)
const VOILE_OPACITE = 0.78;            // les pays voisins restent devinables : pour se repérer
const ECART_CONTOUR_M = 1800;          // l'écart au plus des contours simplifiés (carte_departements.TOLERANCE_M)
const CLE_ESPECE = "champi-espece";    // gardées dans le navigateur (voir a-propos.html)
const CLE_DEPARTEMENT = "champi-departement";
const CLE_FOND = "champi-fond";
const NIVEAU_COURT = ["hors saison", "défavorable", "possible", "par endroits", "favorable"];
// Une espèce jugée par département (la morille, especes.par_departement) : trois états seulement
// (redaction.COURTS_PERIODE).
const COURT_PERIODE = { 0: "hors saison", 1: "pas en ce moment", 3: "c'est la période" };
const OPACITE = 175;                   // sur 255 : le fond de carte reste lisible
const PROTEGE = 252;                   // code d'une case protégée (hachures)
const CENTRES_ANTIPOISON = [           // centres-antipoison.net, vérifié le 2026-10-31
  ["Angers", 47.47, -0.55, "02 41 48 21 21"], ["Bordeaux", 44.84, -0.58, "05 56 96 40 80"],
  ["Lille", 50.63, 3.06, "08 00 59 59 59"], ["Lyon", 45.76, 4.84, "04 72 11 69 11"],
  ["Marseille", 43.30, 5.37, "04 91 75 25 25"], ["Nancy", 48.69, 6.18, "03 83 22 50 50"],
  ["Paris", 48.86, 2.35, "01 40 05 48 48"], ["Toulouse", 43.60, 1.44, "05 61 77 74 47"],
];

const fr = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const fr2 = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fr1 = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...enfants) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const e of enfants) n.append(e);
  return n;
};

function versMerc(lat, lon) {
  return [R * lon * Math.PI / 180, R * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360))];
}
function latDeY(y) {
  return (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * 180 / Math.PI;
}

function lire(cle) {
  try { return localStorage.getItem(cle); } catch { return null; }
}
function ecrire(cle, v) {
  try { localStorage.setItem(cle, v); } catch { /* navigation privée : sans conséquence */ }
}

// Un réseau faible (en forêt) : deux nouveaux essais, espacés, avant de dire que la carte manque.
async function aller(url) {
  for (const attente of [1000, 4000]) {
    try {
      const r = await fetch(url);
      if (r.status < 500) return r;
    } catch { /* coupure : on réessaie */ }
    await new Promise((fin) => setTimeout(fin, attente));
  }
  return fetch(url);
}

// Décode un PNG en octets RVBA bruts : sans conversion de couleur ni prémultiplication (ce
// sont des données, pas une image), et hors du fil principal.
async function pixels(url) {
  const r = await aller(url);
  if (!r.ok) throw new Error(`${url} : ${r.status}`);
  return pixelsDe(await r.blob());
}

async function pixelsDe(blob) {
  const bmp = await createImageBitmap(blob, { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  const c = document.createElement("canvas");
  c.width = bmp.width;
  c.height = bmp.height;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(bmp, 0, 0);
  bmp.close();
  return { l: c.width, h: c.height, d: ctx.getImageData(0, 0, c.width, c.height).data };
}

// Mémoire bornée : les plus anciennes entrées partent d'abord.
function memoire(taille, charger) {
  const m = new Map();
  return (cle) => {
    if (m.has(cle)) {
      const v = m.get(cle);
      m.delete(cle);
      m.set(cle, v);
      return v;
    }
    const p = charger(cle).catch((e) => { m.delete(cle); throw e; });
    m.set(cle, p);
    if (m.size > taille) m.delete(m.keys().next().value);
    return p;
  };
}

// Une couleur par classe visible (--classe-1, --classe-2…), la première restant transparente.
function couleurs(n) {
  const s = getComputedStyle(document.documentElement);
  const hex = (v) => {
    const h = s.getPropertyValue(v).trim().replace("#", "");
    return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  };
  const classes = [null, ...Array.from({ length: n - 1 }, (_, k) => hex(`--classe-${k + 1}`))];
  return { classes, hachure: hex("--hachure"), exploration: hex("--exploration"),
           // Un verdict (hors saison, défavorable, possible, par endroits, favorable), comme la légende.
           niveaux: [hex("--niveau-0"), hex("--niveau-1"), ...classes.slice(2, 5)] };
}

function classeDe(v, classes) {
  for (let k = 0; k < classes.length; k++) if (v < classes[k].seuil) return k;
  return classes.length - 1;
}

async function demarrer() {
  // Le lien d'accès à la carte fine (#fine=…) : lu avant tout, et retiré aussitôt de la barre
  // d'adresse.
  const lien = lireLien(location.hash);
  if (lien.cle !== null) {
    history.replaceState(null, "", location.pathname + location.search + (lien.reste ? `#${lien.reste}` : ""));
  }
  // Un autre lien ouvert dans le même onglet : seul ce qui suit le « # » change, et le navigateur ne
  // recharge pas la page de lui-même.
  window.addEventListener("hashchange", () => {
    if (/(^#|&)(departement|espece|jour|autour|fine)\b/.test(location.hash)) location.reload();
  });
  const [carte, regles] = await Promise.all([
    aller("data/carte.json").then((r) => r.json()),
    aller("data/especes.json").then((r) => r.json()),
  ]);
  const especes = Object.fromEntries(regles.especes.map((e) => [e.code, e]));
  // Une espèce des prés n'a pas de carte fine (les prés sont presque tous privés) : pas de
  // calque, un bandeau sur la carte le dit, et le panneau garde départements et communes.
  const desPres = (code) => especes[code]?.milieu === "pre";
  // Une espèce jugée par département : ni forêt ni carré colorés, chaque département à son verdict.
  const parDep = (code) => Boolean(especes[code]?.par_departement);
  const niveauPeriode = (n) => (n === 0 ? 0 : n >= 3 ? 3 : 1);          // redaction.niveau_periode
  const mot = (code, n) => (parDep(code) ? COURT_PERIODE[niveauPeriode(n)] : NIVEAU_COURT[n]);
  const communs = regles.communs;
  const deps = Object.fromEntries(carte.departements.map((d) => [d.code, d]));
  const B = carte.blocs;
  const blocsPresents = new Set(B.liste);
  // La carte publique, par zones de 250 m (carte.zones) ; la carte fine, par cases de 50 m, pour
  // qui a la clé (carte.fine : ses couches sont chiffrées). Sans carte.zones (un essai sur le
  // poste, habitat en clair), la carte fine est la seule.
  const Z = carte.zones;
  const gardee = await cleGardee(carte.fine);
  let cleFine = gardee?.cle ?? null, brutFine = gardee?.brut ?? null;
  const ouvrirFine = async (brut) => {
    cleFine = await importer(brut);
    brutFine = brut;
    garder(carte.fine.id, brut);
  };
  // Venu par le lien d'accès : la carte s'ouvre d'emblée aux cases de 50 m (installerFine le dit).
  // Un appareil qui a déjà la clé n'en a pas besoin : rien à annoncer.
  let parLien = null;
  if (lien.cle !== null && Z && !cleFine) {
    const brut = await cleDuLien(lien.cle, carte.fine);
    parLien = brut ? "ouverte" : carte.fine ? "refuse" : "absente";
    if (brut) { await ouvrirFine(brut); evenement("carte-fine-par-lien"); }
  }
  const modeFin = () => !Z || cleFine !== null;
  // Ce que montre la vue rapprochée au zoom `z` (arrondi, celui des tuiles) : les cases de 50 m de la
  // carte fine dès FIN, les zones de 250 m avant (2026-11-08 : du pixel de 1,15 km à la case de
  // 50 m d'un coup, l'écart était trop grand). Sans carte fine, les zones à tout zoom.
  const casesA = (z) => modeFin() && (!Z || z >= FIN);
  const leg = carte.legendes;
  const pal = couleurs(carte.classes.length);

  // Couleur de chaque code d'indice (0-255), calculée une fois : RVBA à plat.
  // `classeMin` : la classe la plus basse qu'on garde (« Bon et plus » = 3) ; les autres restent
  // sans couleur. Un affichage seulement, le calcul ne change pas ; non gardé d'une visite à l'autre.
  const TABLE = new Uint8ClampedArray(256 * 4);
  let classeMin = 1;
  const remplirTable = () => {
    TABLE.fill(0);
    for (let code = 0; code <= carte.echelle; code++) {
      const k = classeDe(code / carte.echelle, carte.classes);
      if (k >= classeMin) TABLE.set([...pal.classes[k], OPACITE], code * 4);
    }
  };
  remplirTable();

  // --- Jour de référence et fraîcheur -------------------------------------------
  const aujourdhui = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Paris" });
  let jourDepart = carte.jours.findIndex((j) => j.date === aujourdhui);
  if (jourDepart < 0) jourDepart = 0;
  if (carte.jours[0].date < aujourdhui) {
    const p = $("perime");
    p.hidden = false;
    p.textContent = `Cette carte a été calculée le ${dateLongue(carte.jours[0].date)} : la mise à jour ` +
      "quotidienne n'a pas eu lieu. Les jours proposés commencent donc avant aujourd'hui.";
  }
  // Un jour (son rang dans carte.jours) ou un mois de la saison typique (« t10 » : octobre), que
  // la carte lit comme un jour de plus (data/apercu/<espèce>_t10.png, data/vue/t10.png…) ; un mois
  // vaut son 15 pour la saison (le verdict des carrés, la fenêtre d'une case).
  const typiqueDe = (k) => (typeof k === "string" && k[0] === "t" ? Number(k.slice(1)) : null);
  const jourDe = (k) => {
    const mois = typiqueDe(k);
    if (mois) {
      const a = Number(aujourdhui.slice(0, 4));
      return { annee: a, num: Date.UTC(a, mois - 1, 15) / 864e5, k };
    }
    const [a, m, j] = carte.jours[k].date.split("-").map(Number);
    return { annee: a, num: Date.UTC(a, m - 1, j) / 864e5, k };
  };

  // --- Données à la demande --------------------------------------------------------
  const resumes = memoire(8, (dep) => fetch(`data/resumes/${dep}.json`).then((r) => r.json()));
  const octets = async (chemin) => {
    const px = await pixels(chemin);
    const v = new Uint8Array(px.l * px.h);
    for (let i = 0; i < v.length; i++) v[i] = px.d[i * 4];
    return v;
  };
  const vues = memoire(3, (k) => octets(`data/vue/${k}.png`));
  const vuesFines = memoire(3, (k) => octets(`data/vue_fine/${k}.png`));
  const apercus = memoire(6, async (cle) => {
    const px = await pixels(`data/apercu/${cle}.png`);
    const v = new Uint8Array(px.l * px.h);
    for (let i = 0; i < v.length; i++) v[i] = px.d[i * 4];
    return v;
  });
  const annexes = memoire(2, (nom) => fetch(nom).then((r) => r.json()));   // communes, zones protégées
  // La saison typique (champi/saison_typique.py) : la météo moyenne d'un mois, par espèce, en table.
  const T = carte.typique;
  const typiques = memoire(6, (cle) => octets(`data/typique/${cle}.png`));

  // Habitat d'un bloc : les cases boisées, à plat, plus ce qu'il faut pour dessiner. La couche
  // « d » (champi.sol) : bits 0-6 = pH du sol × 10, bit 7 = zone urbanisée, dont les bois ne
  // comptent pas comme forêt. Une release ancienne peut ne pas l'avoir : rien n'est alors exclu.
  // Une couche d'un bloc : chiffrée (a, b, d de la carte fine) ou en clair (c, ou un essai sur le poste).
  async function couche(nom, l) {
    if (!carte.fine || l === "c") return pixels(`habitat/blocs/${nom}_${l}.png`);
    if (!cleFine) throw new Error("carte fine verrouillée");
    const url = `habitat/fin/${carte.fine.id}/${nom}_${l}.bin`;
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url} : ${r.status}`);
    const png = await dechiffrer(cleFine, `${nom}_${l}.png`, await r.arrayBuffer());
    return pixelsDe(new Blob([png], { type: "image/png" }));
  }
  const habitats = memoire(40, async (nom) => {
    const [a, b, c, d] = await Promise.all([...["a", "b", "c"].map((l) => couche(nom, l)),
      couche(nom, "d").catch(() => null)]);
    const [bx, by] = nom.split("_").map(Number);
    const n = B.taille * B.taille;
    const essence = new Uint8Array(n), protege = new Uint8Array(n), commune = new Uint16Array(n);
    const urbain = new Uint8Array(n);
    const foret = [];
    for (let i = 0; i < n; i++) {
      const q = i * 4;
      essence[i] = a.d[q + 2] & 15;
      protege[i] = c.d[q + 2];
      commune[i] = (c.d[q] << 8) | c.d[q + 1];
      urbain[i] = d ? d.d[q] >> 7 : 0;
      if (essence[i] > 0 && !urbain[i]) foret.push(i);
    }
    const nf = foret.length;
    const cases = {
      lat: new Float64Array(nf), lon: new Float64Array(nf), altitude: new Float64Array(nf),
      ensoleillement: new Float64Array(nf), pente: new Float64Array(nf), essence: new Uint8Array(nf),
      ouverte: new Uint8Array(nf), public: new Uint8Array(nf), roche: new Uint8Array(nf), orientation: new Uint8Array(nf),
      ph: new Uint8Array(nf), relief: new Float32Array(nf),
    };
    // Crêtes : la position de chaque case dans le relief, lue sur l'altitude du bloc entier.
    const altitudes = new Float64Array(n);
    for (let i = 0; i < n; i++) altitudes[i] = ((a.d[i * 4] << 8) | a.d[i * 4 + 1]) - B.altitude_decalage;
    const relief = positionRelief(altitudes, B.taille, communs);
    const y1 = (by + 1) * B.cote, x0 = bx * B.cote;
    foret.forEach((i, f) => {
      const q = i * 4, lig = Math.floor(i / B.taille), col = i % B.taille;
      cases.lat[f] = latDeY(y1 - (lig + 0.5) * B.pas);
      cases.lon[f] = (x0 + (col + 0.5) * B.pas) / R * 180 / Math.PI;
      cases.altitude[f] = ((a.d[q] << 8) | a.d[q + 1]) - B.altitude_decalage;
      cases.essence[f] = essence[i];
      cases.ouverte[f] = (a.d[q + 2] >> 4) & 1;
      cases.public[f] = (a.d[q + 2] >> 5) & 1;
      cases.pente[f] = b.d[q];
      cases.ensoleillement[f] = (b.d[q + 1] - 100) / 100;
      cases.roche[f] = b.d[q + 2] & 3;
      cases.orientation[f] = b.d[q + 2] >> 2;
      cases.ph[f] = d ? d.d[q] & 127 : 0;
      cases.relief[f] = relief[i];
    });
    return { nom, essence, protege, commune, urbain, foret: Int32Array.from(foret), cases, prep: null };
  });

  const meteos = memoire(40, async (nom) => {
    const v = new Int16Array(await fetch(`data/meteo/${nom}.bin`).then((r) => r.arrayBuffer()));
    const [ni, nj, i0, j0] = v;
    const n = ni * nj, M = carte.meteo;
    const champs = {};
    M.champs.forEach((c, k) => {
      const f = new Float32Array(n);
      for (let i = 0; i < n; i++) f[i] = v[4 + k * n + i] / 10;
      champs[c] = f;
    });
    const arrondi = (x) => Math.round(x * 1e4) / 1e4;
    return {
      lats: Array.from({ length: ni }, (_, i) => arrondi(M.lat0 + (i0 + i) * M.pas)),
      lons: Array.from({ length: nj }, (_, j) => arrondi(M.lon0 + (j0 + j) * M.pas)),
      champ: (c) => champs[c],
    };
  });

  // Une espèce des prés se peint commune par commune : la commune de chaque case (couche « c »
  // seule, légère) et l'indice moyen des prés de chaque commune (data/communes/<espèce>_<jour>.png).
  // La couche c, toujours en clair : la commune et la zone protégée de chaque case.
  const couchesC = memoire(60, async (nom) => {
    const c = await pixels(`habitat/blocs/${nom}_c.png`);
    const n = B.taille * B.taille, commune = new Uint16Array(n), protege = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      commune[i] = (c.d[i * 4] << 8) | c.d[i * 4 + 1];
      protege[i] = c.d[i * 4 + 2];
    }
    return { commune, protege };
  });
  const communesBloc = async (nom) => (await couchesC(nom)).commune;

  // Les zones de 250 m d'un bloc (champi/zones.py) : celles qui ont de la forêt, à plat, comme
  // les cases de la carte fine, avec leur habitat déjà calculé pour chaque espèce.
  const zoneDe = (lig, col) => Math.min(Math.floor(lig / Z.facteur), Z.n - 1) * Z.n
    + Math.min(Math.floor(col / Z.facteur), Z.n - 1);
  const zonesBloc = memoire(40, async (nom) => {
    const px = await pixels(`data/zones/${nom}.png`);
    const N = Z.n, NN = N * N, E = Z.especes.length;
    const plan = (p, i) => px.d[(p * NN + i) * 4];
    const [bx, by] = nom.split("_").map(Number);
    const y1 = (by + 1) * B.cote, x0 = bx * B.cote;
    // Centre d'une zone, en cases : la dernière de chaque ligne prend les 7 dernières cases.
    const centre = (r) => (r === N - 1 ? (r * Z.facteur + B.taille) / 2 : (r + 0.5) * Z.facteur);
    const drapeaux = new Uint8Array(NN), rang = new Int32Array(NN).fill(-1), avec = [];
    for (let i = 0; i < NN; i++) {
      drapeaux[i] = plan(E + 3, i);
      if (drapeaux[i] & 1) { rang[i] = avec.length; avec.push(i); }
    }
    const nz = avec.length;
    const cases = { lat: new Float64Array(nz), lon: new Float64Array(nz), altitude: new Float64Array(nz),
                    ensoleillement: new Float64Array(nz), habitat: {} };
    for (const code of Z.especes) cases.habitat[code] = new Float32Array(nz);
    avec.forEach((i, f) => {
      const r = Math.floor(i / N), q = i % N;
      cases.lat[f] = latDeY(y1 - centre(r) * B.pas);
      cases.lon[f] = (x0 + centre(q) * B.pas) / R * 180 / Math.PI;
      cases.altitude[f] = ((plan(E, i) << 8) | plan(E + 1, i)) - Z.altitude_decalage;
      cases.ensoleillement[f] = (plan(E + 2, i) - 100) / 100;
      Z.especes.forEach((code, k) => { cases.habitat[code][f] = plan(k, i) / 255; });
    });
    return { drapeaux, rang, cases, prep: null };
  });
  const tablesCommunes = memoire(4, async (cle) => {
    const px = await pixels(`data/communes/${cle}.png`);
    const v = new Uint8Array(px.l * px.h);
    for (let i = 0; i < v.length; i++) v[i] = px.d[i * 4];
    return v;
  });
  const codesCommunes = memoire(60, async (cle) => {
    const [nom, esp, k] = cle.split("|");
    const [commune, table] = await Promise.all([communesBloc(nom), tablesCommunes(`${esp}_${k}`)]);
    const codes = new Uint8Array(commune.length);
    for (let i = 0; i < codes.length; i++) codes[i] = commune[i] ? table[commune[i]] : 0;
    return codes;
  });

  // Codes d'un bloc pour l'espèce et le jour : un octet par case, comme l'aperçu. « Forêts
  // publiques seulement » laisse les autres sans couleur.
  const cleCodes = (nom, esp, k, publiques, fin) => `${nom}|${esp}|${k}|${publiques ? 1 : 0}|${fin ? 1 : 0}`;
  const codesBlocs = memoire(60, async (cle) => {
    const [nom, esp, k, publiques, fin] = cle.split("|");
    const kk = typiqueDe(k) ? k : Number(k);
    if (fin === "0") return codesZones(nom, esp, kk, publiques === "1");
    const h = await habitats(nom);
    const ind = await indicesBloc(h, nom, esp, kk);
    const codes = new Uint8Array(B.taille * B.taille);
    h.foret.forEach((i, f) => {
      if (publiques === "1" && !h.cases.public[f]) return;
      codes[i] = h.protege[i] ? PROTEGE : Math.min(carte.echelle, Math.round(ind[f] * carte.echelle));
    });
    return codes;
  });

  // La carte publique : l'indice de chaque zone de 250 m, peint sur toutes ses cases ; les cases
  // protégées des zones boisées restent hachurées (couche c, en clair).
  // L'indice des cases (ou des zones) d'un bloc : la météo du jour, ou celle, moyenne, d'un mois.
  async function indicesBloc(h, nom, esp, k) {
    const mois = typiqueDe(k);
    if (mois) return indicesTypiques(especes[esp], h.cases, await typiques(`${esp}_${mois}`), T, communs);
    const m = await meteos(nom);
    if (!h.prep) h.prep = preparer(h.cases, m);
    return indices(especes[esp], h.prep, m, jourDe(k), communs);
  }

  async function codesZones(nom, esp, k, publiques) {
    const [z, cc] = await Promise.all([zonesBloc(nom), couchesC(nom)]);
    const ind = await indicesBloc(z, nom, esp, k);
    const parZone = new Uint8Array(Z.n * Z.n);
    z.rang.forEach((f, i) => {
      if (f >= 0 && !(publiques && !(z.drapeaux[i] & 2))) parZone[i] = Math.min(carte.echelle, Math.round(ind[f] * carte.echelle));
    });
    const codes = new Uint8Array(B.taille * B.taille);
    for (let lig = 0; lig < B.taille; lig++) {
      for (let col = 0; col < B.taille; col++) {
        const i = lig * B.taille + col, zi = zoneDe(lig, col);
        codes[i] = cc.protege[i] && (z.drapeaux[zi] & 4) ? PROTEGE : parZone[zi];
      }
    }
    return codes;
  }

  // Mode exploration : les cases boisées qui passent les filtres (essence, roche, altitude,
  // exposition, forêts publiques), sans météo ni saison, sur la même grille que l'indice.
  const RETENUE = 1;
  const codesFiltre = memoire(60, async (cle) => {
    const k = cle.indexOf("#");
    const nom = cle.slice(0, k), f = JSON.parse(cle.slice(k + 1));
    const h = await habitats(nom);
    const c = h.cases;
    const essences = new Set(f.essences), roches = new Set(f.roches), orientations = new Set(f.orientations);
    const codes = new Uint8Array(B.taille * B.taille);
    h.foret.forEach((i, q) => {
      if (!essences.has(c.essence[q]) || !roches.has(c.roche[q]) || !orientations.has(c.orientation[q])) return;
      if (c.altitude[q] < f.altitude[0] || c.altitude[q] > f.altitude[1] || (f.publique && !c.public[q])) return;
      codes[i] = h.protege[i] ? PROTEGE : RETENUE;
    });
    return codes;
  });

  // --- État ---------------------------------------------------------------------
  // Un lien d'une page du site (#departement=85&espece=cepe&jour=2026-11-03 ; derrière un « ? » avant
  // le 2026-12-22, toujours lu) l'emporte sur ce que le navigateur a gardé ; le jour se donne par sa
  // date, pas par son rang.
  const demande = new URLSearchParams([lien.reste, location.search.slice(1)].filter(Boolean).join("&"));
  const depDemande = deps[demande.get("departement")]?.centre ? demande.get("departement") : null;
  const jourDemande = carte.jours.findIndex((j) => j.date === demande.get("jour"));
  const memoDep = lire(CLE_DEPARTEMENT);
  const etat = {
    // Sans lien ni choix gardé, aucun (null) : la carte s'ouvre sur la France et le panneau le dit, tant
    // que la position ou l'utilisateur n'en choisit pas. Jamais un département par défaut : jusqu'au
    // 2026-12-22, un nouveau visiteur lisait les verdicts de la Haute-Savoie sans qu'on le lui dise.
    departement: depDemande ?? (deps[memoDep]?.centre ? memoDep : null),
    espece: [demande.get("espece"), lire(CLE_ESPECE)].find((c) => especes[c]) ?? carte.especes[0].code,
    jour: jourDemande >= 0 ? jourDemande : jourDepart,
    typique: null,      // la saison typique : le mois montré (1-12), ou null pour la météo du jour
    filtre: null,       // mode exploration : les critères, ou null pour l'indice
    publiques: false,   // l'indice des seules forêts publiques (régime forestier)
  };

  // Ce que peint la carte : le jour choisi, ou le mois de la saison typique.
  const kCarte = () => (etat.typique ? `t${etat.typique}` : etat.jour);
  const libelleCarte = () => (etat.typique ? `saison typique ${MOIS_DE[etat.typique - 1]}`
    : carte.jours[etat.jour].libelle);
  // La carte s'ouvre toujours sur la météo du jour (2026-12-23) ; hors saison (carte du jour vide pour
  // l'espèce, carte.typique.especes[code].calme), le bandeau le dit et propose un mois typique : le mois
  // courant s'il compte, sinon le meilleur mois de l'espèce.
  const rienAujourdhui = () => !etat.typique && !etat.filtre && etat.jour === jourDepart &&
    Boolean(T?.especes?.[etat.espece]?.calme);
  const moisTypique = (code) => {
    const parts = T.especes[code].parts, ici = Number(aujourdhui.slice(5, 7));
    const max = Math.max(...parts);
    return parts[ici - 1] >= max / 2 && max > 0 ? ici : parts.indexOf(max) + 1;
  };

  // --- Feuille du bas (téléphone) --------------------------------------------------------
  // Repliée, elle montre la poignée, les espèces et les jours ; une case ouverte, son indice.
  let caseCourante = null;            // { ll, popup } : la case touchée, montrée
  let detailOuvert = false;           // le détail d'une case, ouvert une fois, le reste pour les suivantes
  const feuille = installerFeuille($("panneau"), $("poignee"), {
    bas: () => {
      const ref = caseCourante ? ($("case").querySelector(".score") ?? $("case")) : $("choix-jour");
      return ref.offsetTop + ref.offsetHeight + 8;        // avant la ligne suivante, jamais coupée en deux
    },
  });

  // --- Carte ----------------------------------------------------------------------
  const ba = carte.apercu.bornes;
  const france = L.latLngBounds([ba.sud, ba.ouest], [ba.nord, ba.est]);
  // La carte reste sur la France métropolitaine et la Corse (2026-12-23) : on ne dézoome pas au-delà
  // de la vue qui la contient, et on ne s'en éloigne pas.
  const map = L.map("carte", { maxZoom: 18, maxBoundsViscosity: 1, zoomSnap: 0.5 });
  const borner = () => {
    if (!(map.getSize().x > 0)) return;
    map.options.minZoom = 0;                         // getBoundsZoom s'arrête au minimum en place
    const z = Math.min(SYNTHESE - 1, map.getBoundsZoom(france));
    // Sur téléphone, la feuille et la légende couvrent le bas de la carte (--feuille-bas, style.css) :
    // la marge s'ajoute au sud, sinon la Corse reste dessous.
    const zone = map.getContainer().querySelector(".leaflet-bottom");
    const couvert = zone ? parseFloat(getComputedStyle(zone).bottom) || 0 : 0;
    const bornes = france.pad(0.1);
    if (couvert) bornes.extend(map.unproject(map.project(france.getSouthWest(), z).add([0, couvert + 70]), z));
    map.setMaxBounds(bornes);
    map.setMinZoom(z);
  };
  const d0 = deps[etat.departement];
  const vueInitiale = () => map.fitBounds(d0?.bornes ? [[d0.bornes[0], d0.bornes[1]], [d0.bornes[2], d0.bornes[3]]] : france);
  vueInitiale();
  // Un conteneur encore sans taille (onglet en arrière-plan, mise en page tardive) : la vue
  // se recale dès qu'il en prend une.
  let vueFaite = map.getSize().x > 0;
  new ResizeObserver(() => {
    map.invalidateSize();
    borner();
    if (!vueFaite && map.getSize().x > 0) { vueFaite = true; vueInitiale(); }
  }).observe($("carte"));
  map.attributionControl.setPrefix(false);
  // Les fonds : le plan IGN grisé par défaut (les couleurs de l'indice ressortent), le même avec
  // l'estompage du relief (vallées, versants), ou les photographies aériennes. Le choix est gardé.
  const plan = () => L.tileLayer(PLAN,
    { maxZoom: 19, className: "fond-gris", attribution: "Fond © IGN" });
  const fonds = {
    plan: [plan()],
    relief: [plan(), L.tileLayer(wmts("ELEVATION.ELEVATIONGRIDCOVERAGE.SHADOW", "image/png", "estompage_grayscale"),
      { maxZoom: 19, maxNativeZoom: 15, className: "estompage", attribution: "Relief © IGN" })],
    photo: [L.tileLayer(wmts("ORTHOIMAGERY.ORTHOPHOTOS", "image/jpeg"), { maxZoom: 19, attribution: "Photographies © IGN" })],
  };
  let fond = fonds[lire(CLE_FOND)] ? lire(CLE_FOND) : "plan";
  for (const c of fonds[fond]) c.addTo(map);
  // L'indice dans son calque, entre le fond et la marque de position : en mode « produit »
  // sur le plan et le relief, les noms et les routes du plan restent lisibles sous les couleurs
  // (style.css) ; pas sur les photos, qu'il assombrirait.
  map.createPane("indice").style.zIndex = 350;
  const marquerFond = () => map.getContainer().classList.toggle("sur-photo", fond === "photo");
  marquerFond();
  // Les contours des départements, au-dessus de l'indice et sous les marques (installés plus bas).
  map.createPane("contours").style.zIndex = 390;
  map.getPane("contours").style.pointerEvents = "none";
  map.attributionControl.addAttribution('<span class="large">Indice : météo Météo-France et ECMWF via Open-Meteo, ' +
    'forêts et relief IGN, roches BRGM</span><span class="etroit">Météo-France, ECMWF, Open-Meteo · BRGM</span>');

  const ControleFonds = L.Control.extend({
    onAdd() {
      const div = L.DomUtil.create("div", "fonds");
      L.DomEvent.disableClickPropagation(div);
      for (const [cle, nom] of [["plan", "Plan"], ["relief", "Relief"], ["photo", "Photos"]]) {
        const bt = el("button", { type: "button", "aria-pressed": String(cle === fond) }, nom);
        bt.addEventListener("click", () => {
          for (const c of fonds[fond]) map.removeLayer(c);
          fond = cle;
          ecrire(CLE_FOND, cle);
          marquerFond();
          for (const c of fonds[cle]) c.addTo(map);
          div.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === bt)));
        });
        div.append(bt);
      }
      return div;
    },
  });
  new ControleFonds({ position: "topright" }).addTo(map);
  // La légende compacte, posée sur la carte (2026-12-06) : celle du panneau est souvent sous la
  // ligne de flottaison. Remplie par legende(), à chaque changement de niveau.
  const ControleLegende = L.Control.extend({
    onAdd() {
      const div = L.DomUtil.create("div", "legende-carte");
      div.id = "legende-carte";
      div.setAttribute("aria-hidden", "true");   // la légende du panneau reste la référence
      L.DomEvent.disableClickPropagation(div);
      return div;
    },
  });
  new ControleLegende({ position: "bottomleft" }).addTo(map);

  // Le tracé de la France (les contours des départements, en unités de leur dessin), pour voiler
  // l'étranger et découper les couleurs des vues larges : sans lui (pas encore chargé), ni l'un ni l'autre.
  let trace = null;                    // { path, x0, y1, kx, ky }
  // La France d'une tuile, peinte en opaque, élargie de l'écart de la simplification (rien de la
  // France n'est rogné) et d'au moins un pixel et demi (pas de couture entre deux départements).
  function peindreFrance(ctx, coords) {
    const res = MONDE / (256 * 2 ** coords.z);
    const tx = coords.x * 256 * res - MONDE / 2, ty = MONDE / 2 - coords.y * 256 * res;
    ctx.save();
    ctx.setTransform(trace.kx / res, 0, 0, trace.ky / res, (trace.x0 - tx) / res, (ty - trace.y1) / res);
    ctx.lineJoin = "round";
    ctx.lineWidth = Math.max(3 * res, 2 * ECART_CONTOUR_M) / trace.kx;
    ctx.fill(trace.path);
    ctx.stroke(trace.path);
    ctx.restore();
  }
  function decouper(ctx, coords) {
    if (!trace) return;
    const masque = document.createElement("canvas");
    masque.width = masque.height = 256;
    peindreFrance(masque.getContext("2d"), coords);
    ctx.globalCompositeOperation = "destination-in";
    ctx.drawImage(masque, 0, 0);
    ctx.globalCompositeOperation = "source-over";
  }
  // Le voile sur ce qui n'est pas la France (mer comprise), au-dessus de l'indice et sous les
  // contours. De près, il s'efface : on est chez soi, et le tracé simplifié se verrait.
  map.createPane("voile").style.zIndex = 380;
  map.getPane("voile").style.pointerEvents = "none";
  const Voile = L.GridLayer.extend({
    createTile(coords) {
      const tuile = document.createElement("canvas");
      tuile.width = tuile.height = 256;
      const ctx = tuile.getContext("2d");
      ctx.globalAlpha = VOILE_OPACITE;
      ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--surface-2").trim();
      ctx.fillRect(0, 0, 256, 256);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "destination-out";
      peindreFrance(ctx, coords);
      return tuile;
    },
  });

  // Position Mercator du centre de chaque pixel d'une tuile.
  function axes(coords) {
    const n = 256 * 2 ** coords.z;
    const xs = new Float64Array(256), ys = new Float64Array(256);
    for (let i = 0; i < 256; i++) {
      xs[i] = ((coords.x * 256 + i + 0.5) / n) * MONDE - MONDE / 2;
      ys[i] = MONDE / 2 - ((coords.y * 256 + i + 0.5) / n) * MONDE;
    }
    return { xs, ys };
  }

  // Une commune entière peinte (espèces des prés) : plus transparente, le fond reste lisible.
  const OPACITE_COMMUNES = 120;
  function peindre(o, p, code, hachure, alpha = 0) {
    if (code === PROTEGE) {             // hachures : « réglementation propre », jamais un gris plein
      if (hachure) { o[p] = pal.hachure[0]; o[p + 1] = pal.hachure[1]; o[p + 2] = pal.hachure[2]; o[p + 3] = 150; }
      return;
    }
    const t = code * 4;
    o[p] = TABLE[t]; o[p + 1] = TABLE[t + 1]; o[p + 2] = TABLE[t + 2];
    o[p + 3] = alpha && TABLE[t + 3] ? alpha : TABLE[t + 3];
  }

  // Vue large : l'aperçu national.
  const g = carte.apercu.grille;
  let apercu = null;
  const Apercu = L.GridLayer.extend({
    createTile(coords) {
      const tuile = document.createElement("canvas");
      tuile.width = tuile.height = 256;
      if (!apercu || etat.filtre || parDep(etat.espece)) return tuile;   // l'exploration ne se lit que de près
      if (vueFrance()) return tuile;                // la vue France : les carrés (calqueCarres)
      const alpha = desPres(etat.espece) ? OPACITE_COMMUNES : 0;
      const { xs, ys } = axes(coords);
      const ctx = tuile.getContext("2d");
      const img = ctx.createImageData(256, 256);
      for (let j = 0; j < 256; j++) {
        const lig = Math.floor((g.y1 - ys[j]) / g.pas);
        if (lig < 0 || lig >= g.ny) continue;
        for (let i = 0; i < 256; i++) {
          const col = Math.floor((xs[i] - g.x0) / g.pas);
          if (col < 0 || col >= g.nx) continue;
          const code = apercu[lig * g.nx + col];
          if (code <= carte.echelle) peindre(img.data, (j * 256 + i) * 4, code, false, alpha);
        }
      }
      ctx.putImageData(img, 0, 0);
      decouper(ctx, coords);
      return tuile;
    },
  });
  const calqueApercu = new Apercu({ pane: "indice", maxZoom: DETAIL - 0.5, updateWhenZooming: false }).addTo(map);

  // Vue France (zoom sous SYNTHESE) : chaque carré de 9,2 km au verdict des départements, comme la
  // carte de l'accueil (export_france.verdicts_carres) et « Que chercher ici ? » (mêmes données,
  // data/vue) ; rien sous carre_min_km2 de forêt. Les espèces des prés gardent leurs communes.
  const versLat = (y) => (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * 180 / Math.PI;
  // Trois grilles, pour qu'une case garde à peu près la même taille à l'écran (4 pixels) : 18,4 km
  // au zoom 5 (quatre carrés de 9,2 km regroupés, pondérés par leur forêt : le même verdict), 9,2 km
  // au zoom 6, 4,6 km au zoom 7. Sans le regroupement, au zoom 5, un carré de 9,2 km ne faisait plus
  // que 2 pixels : la vue la plus large redevenait mouchetée (2026-11-07). Sans vue_fine (export
  // d'avant), la grille de 9,2 km la remplace.
  const V9 = carte.vue;
  const GRILLES = V9?.carre_min_km2 ? {
    gros: { ...V9, facteur: V9.facteur * 2, nx: Math.ceil(V9.nx / 2), ny: Math.ceil(V9.ny / 2),
            carre_min_km2: V9.carre_min_km2 * 4, lire: vues, regroupe: 2, source: V9 },
    moyen: { ...V9, lire: vues, regroupe: 1, source: V9 },
    ...(carte.vue_fine ? { fin: { ...V9, ...carte.vue_fine, lire: vuesFines, regroupe: 1, source: carte.vue_fine } } : {}),
  } : {};
  let carres = null;                   // les verdicts de chaque grille, pour l'espèce et le jour affichés
  // Leaflet choisit ses tuiles au zoom arrondi (7,5 → 8) : la vue France s'arrête au même endroit.
  const vueFrance = () => carres !== null && Math.round(map.getZoom()) < SYNTHESE;
  const grilleCarres = () => {
    const z = Math.round(map.getZoom());
    return z >= CARRES_FINS && GRILLES.fin ? "fin" : z <= CARRES_GROS ? "gros" : "moyen";
  };
  const kmCarre = (G) => Math.round(g.pas * G.facteur * Math.cos(46.5 * Math.PI / 180) / 1000);
  async function verdictsCarres(code, k, G) {
    const e = G.especes.indexOf(code);
    if (e < 0) return null;
    const v = await G.lire(k);
    const S = G.source, n = S.nx * S.ny, r = G.regroupe, pas = g.pas * G.facteur, jour = jourDe(k);
    const sortie = new Int8Array(G.nx * G.ny);
    for (let l = 0; l < G.ny; l++) {
      const saison = facteurSaison(especes[code], jour, versLat(g.y1 - (l + 0.5) * pas), communs);
      for (let c = 0; c < G.nx; c++) {
        let s = 0, bon = 0, moyen = 0;                  // forêt (km²), puis ses parts « bon » et « moyen »
        for (let dl = 0; dl < r; dl++) {
          for (let dc = 0; dc < r; dc++) {
            const ls = l * r + dl, cs = c * r + dc;
            if (ls >= S.ny || cs >= S.nx) continue;
            const i = ls * S.nx + cs, si = v[i] / G.km2_par;
            s += si;
            bon += si * v[(1 + 2 * e) * n + i];
            moyen += si * v[(2 + 2 * e) * n + i];
          }
        }
        sortie[l * G.nx + c] = s < G.carre_min_km2 ? -1
          : niveauZone(saison, bon / s / G.parts_par, moyen / s / G.parts_par, carte.niveaux);
      }
    }
    return sortie;
  }
  const Carres = L.GridLayer.extend({
    createTile(coords) {
      const tuile = document.createElement("canvas");
      tuile.width = tuile.height = 256;
      if (!carres || etat.filtre || parDep(etat.espece)) return tuile;
      const G = grilleCarres(), V = GRILLES[G], niveaux = carres[G], pas = g.pas * V.facteur;
      let juges = 0, hors = 0, fermes = 0, bons = 0;                // partage.gris_fondus
      for (const n of niveaux) if (n >= 0) { juges++; if (n === 0) hors++; else if (n === 1) fermes++; else bons++; }
      const fondus = hors > 0 && fermes > 0 && bons < juges * 0.05;
      const { xs, ys } = axes(coords);
      const ctx = tuile.getContext("2d");
      const img = ctx.createImageData(256, 256);
      for (let j = 0; j < 256; j++) {
        const l = Math.floor((g.y1 - ys[j]) / pas);
        if (l < 0 || l >= V.ny) continue;
        for (let i = 0; i < 256; i++) {
          const c = Math.floor((xs[i] - g.x0) / pas);
          if (c < 0 || c >= V.nx) continue;
          const niv = niveaux[l * V.nx + c];
          if (niv < 0) continue;
          const p = (j * 256 + i) * 4;
          img.data.set(pal.niveaux[fondus && niv === 0 ? 1 : niv], p);
          img.data[p + 3] = OPACITE;
        }
      }
      ctx.putImageData(img, 0, 0);
      decouper(ctx, coords);
      return tuile;
    },
  });
  const calqueCarres = new Carres({ pane: "indice", maxZoom: SYNTHESE - 1, updateWhenZooming: false }).addTo(map);

  // Les contours des départements (ADMIN EXPRESS simplifié à ~2 km, data/departements_carte.json, ceux
  // de l'accueil et de la page des départements) : blanc bordé de sombre sur les carrés de la vue
  // France, sombre bordé de blanc sur les pixels de la vue régionale (2026-11-07), jusqu'au zoom 11 ; plus près, la simplification s'écarterait trop des
  // vraies limites (le plan IGN les montre). Remplace les noms de lieux de l'IGN (2026-11-07).
  const calqueContours = L.layerGroup();
  // Deux tracés : les limites ENTRE départements (sans le littoral ni les frontières, qui doublaient
  // ceux du plan avec l'écart de la simplification ; carte_departements.frontieres), en trait fin ;
  // le département choisi (etat.departement), côte comprise, en trait épais. Chacun en deux
  // précisions : ~2 km (departements_carte.json) en vue large ; ~250 m dès le zoom 9
  // (data/contours_fins/, tirés des communes des blocs, chargés à la demande : les limites d'un
  // fichier, le contour du seul département choisi). Chaque tracé : un liseré, puis le trait.
  const traits = { limites: null, choisi: null, limitesFines: null, choisiFin: null };
  let tracesDep = {}, versAnneaux = null, fins = null, codeChoisiFin = null, chargementFins = null;
  const EPAISSEURS = {   // [liseré, trait] : plus épais de près, le département choisi plus épais encore
    limites: (z) => (z < CARRES_FINS ? [3, 1.2] : z < SYNTHESE ? [3.2, 1.4] : [3.5, 1.6]),
    choisi: (z) => (z < CARRES_FINS ? [4.5, 2.2] : z < SYNTHESE ? [5, 2.6] : [6, 3]),
  };
  const rendu = L.canvas({ pane: "contours", padding: 0.3 });
  const tracer = (anneaux) => [L.polyline(anneaux, { renderer: rendu, interactive: false }),
                               L.polyline(anneaux, { renderer: rendu, interactive: false })];
  const montrer = (paire, oui) => {
    for (const l of paire || []) {
      if (oui && !calqueContours.hasLayer(l)) l.addTo(calqueContours);
      else if (!oui && calqueContours.hasLayer(l)) calqueContours.removeLayer(l);
    }
  };
  const finsVoulus = () => Math.round(map.getZoom()) >= CONTOURS_FINS;
  // Les tracés fins : « Mx yl dx dy … », en unités de `unite` m Mercator depuis `origine` (ouest, nord).
  const versAnneauxFins = (d) => d.split("M").filter(Boolean).map((sous) => {
    const n = sous.match(/-?\d+/g).map(Number), [X0, Y1] = fins.origine, k = fins.unite;
    let u = n[0], v = n[1];
    const points = [[versLat(Y1 - v * k), ((X0 + u * k) / R) * 180 / Math.PI]];
    for (let i = 2; i + 1 < n.length; i += 2) {
      u += n[i]; v += n[i + 1];
      points.push([versLat(Y1 - v * k), ((X0 + u * k) / R) * 180 / Math.PI]);
    }
    return points;
  });
  function chargerFins() {
    chargementFins ??= fetch("data/contours_fins/frontieres.json").then((r) => (r.ok ? r.json() : null)).then((c) => {
      if (!c) return;
      fins = c;
      traits.limitesFines = tracer(c.frontieres.flatMap(versAnneauxFins));
      majContours();
    }).catch((err) => console.error(err));
    const code = etat.departement;
    if (!fins || codeChoisiFin === code) return;
    codeChoisiFin = code;
    montrer(traits.choisiFin, false);
    traits.choisiFin = null;
    if (!code) return;
    fetch(`data/contours_fins/${code}.json`).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d || code !== etat.departement) return;
      traits.choisiFin = tracer(versAnneauxFins(d.trace));
      majContours();
    }).catch((err) => console.error(err));
  }
  const majContours = () => {
    const finsPrets = finsVoulus() && traits.limitesFines !== null;
    const voir = map.getZoom() < (finsPrets ? CONTOURS_FINS_JUSQUA : CONTOURS_JUSQUA);
    if (voir !== map.hasLayer(calqueContours)) { if (voir) calqueContours.addTo(map); else map.removeLayer(calqueContours); }
    if (finsVoulus()) chargerFins();
    if (!voir) return;
    const choisiFinPret = finsPrets && traits.choisiFin !== null && codeChoisiFin === etat.departement;
    montrer(traits.limites, !finsPrets);
    montrer(traits.limitesFines, finsPrets);
    montrer(traits.choisi, !choisiFinPret);
    montrer(traits.choisiFin, choisiFinPret);
    // Blanc sur les aplats des carrés (vue France) ; sombre sur le moucheté des pixels (vue
    // régionale), où le blanc se perdait. Le département choisi : toujours sombre bordé de blanc.
    const blanc = Math.round(map.getZoom()) < SYNTHESE;
    for (const [nom, paire] of Object.entries(traits)) {
      if (!paire) continue;
      const style = nom.startsWith("choisi") ? "choisi" : "limites";
      const [l, t] = EPAISSEURS[style](map.getZoom());
      const clair = blanc && style === "limites";
      paire[0].setStyle({ weight: clair ? l * 0.7 : l, color: clair ? "#1d1b17" : "#ffffff", opacity: clair ? 0.15 : 0.9 });
      paire[1].setStyle({ weight: clair ? t * 0.7 : t, color: clair ? "#ffffff" : "#1d1b17",
        opacity: clair ? 0.55 : style === "limites" ? 0.9 : 1 });
    }
  };
  // Les départements d'une espèce jugée par département, chacun à son verdict du jour (ou du mois de
  // la saison typique), carte.periodes. Sous les contours.
  const calquePeriodes = L.layerGroup().addTo(map);
  const renduPeriodes = L.canvas({ pane: "indice", padding: 0.3 });
  const motifs = {};
  function hachures(n) {
    if (motifs[n]) return motifs[n];
    const c = document.createElement("canvas");
    c.width = c.height = 10;
    const x = c.getContext("2d"), teinte = `rgb(${pal.niveaux[n].join(",")})`;
    x.fillStyle = x.strokeStyle = teinte;
    x.globalAlpha = 0.22;
    x.fillRect(0, 0, 10, 10);
    x.globalAlpha = 1;
    x.lineWidth = 3;
    for (const d of [-10, 0, 10]) { x.beginPath(); x.moveTo(d, 0); x.lineTo(d + 10, 10); x.stroke(); }
    motifs[n] = x.createPattern(c, "repeat");
    return motifs[n];
  }
  function peindrePeriodes() {
    calquePeriodes.clearLayers();
    if (!versAnneaux || etat.filtre || !parDep(etat.espece)) return;
    const niveaux = periodeAffichee();
    for (const [code, d] of Object.entries(tracesDep)) {
      const n = niveaux[code];
      if (n === undefined) continue;
      // « C'est la période » en hachures : un département entier, pas une forêt. Couleur de l'indice et
      // sens inverse des zones protégées, grises.
      L.polygon(versAnneaux(d, true), { renderer: renduPeriodes, interactive: false, stroke: false,
        fillColor: n >= 3 ? hachures(n) : `rgb(${pal.niveaux[n].join(",")})`,
        fillOpacity: n >= 3 ? 0.85 : 0.5 }).addTo(calquePeriodes);
    }
  }
  const periodeAffichee = () => {
    const p = carte.periodes?.[etat.espece];
    return (etat.typique ? p?.mois[etat.typique - 1] : p?.jours[etat.jour]) ?? {};
  };
  function majDepartementChoisi() {
    if (!versAnneaux) return;
    montrer(traits.choisi, false);
    const d = tracesDep[etat.departement];
    traits.choisi = d ? tracer(versAnneaux(d, true)) : null;
    majContours();
  }
  fetch("data/departements_carte.json").then((r) => (r.ok ? r.json() : null)).then((c) => {
    if (!c?.cadre) return;
    const [x0, y0, x1, y1] = c.cadre, kx = (x1 - x0) / c.largeur, ky = (y1 - y0) / c.hauteur;
    const versLL = (u, v) => [versLat(y1 - v * ky), ((x0 + u * kx) / R) * 180 / Math.PI];
    // « x y l dx dy dx dy … [z] », au dixième ; `ferme` : un anneau, revenu à son départ.
    versAnneaux = (d, ferme) => d.split("M").filter(Boolean).map((sous) => {
      const n = sous.match(/-?\d+(?:\.\d+)?/g).map(Number);
      let u = n[0], v = n[1];
      const points = [versLL(u, v)];
      for (let i = 2; i + 1 < n.length; i += 2) { u += n[i]; v += n[i + 1]; points.push(versLL(u, v)); }
      if (ferme) points.push(points[0]);
      return points;
    });
    tracesDep = c.traces;
    trace = { path: new Path2D(Object.values(c.traces).join("")), x0, y1, kx, ky };
    new Voile({ pane: "voile", maxZoom: VOILE_JUSQUA, updateWhenZooming: false }).addTo(map);
    calqueApercu.redraw();
    calqueCarres.redraw();
    // Un fichier d'avant les limites : les contours entiers, en trait fin.
    traits.limites = tracer(c.frontieres ? c.frontieres.flatMap((d) => versAnneaux(d, false))
      : Object.values(c.traces).flatMap((d) => versAnneaux(d, true)));
    majDepartementChoisi();
    peindrePeriodes();
  }).catch((err) => console.error(err));
  map.on("zoomend", majContours);
  // Passer le seuil sans changer de niveau de tuiles garderait les tuiles d'avant.
  let coteFrance = vueFrance(), grilleVue = grilleCarres();
  map.on("zoomend", () => {
    if (vueFrance() !== coteFrance) { coteFrance = vueFrance(); calqueApercu.redraw(); legende(); }
    if (grilleCarres() !== grilleVue) { grilleVue = grilleCarres(); legende(); }   // ses tuiles changent de niveau
  });

  // Vue rapprochée : chaque tuile réunit les blocs qu'elle touche, calculés à la demande.
  const Detail = L.GridLayer.extend({
    createTile(coords, fini) {
      const tuile = document.createElement("canvas");
      tuile.width = tuile.height = 256;
      const { xs, ys } = axes(coords);
      const filtre = etat.filtre;
      if (!filtre && parDep(etat.espece)) { setTimeout(() => fini(null, tuile)); return tuile; }
      const codesDe = filtre
        ? (nom) => codesFiltre(`${nom}#${JSON.stringify(filtre)}`)
        : desPres(etat.espece) ? (nom) => codesCommunes(`${nom}|${etat.espece}|${kCarte()}`)
          : (nom) => codesBlocs(cleCodes(nom, etat.espece, kCarte(), etat.publiques, casesA(coords.z)));
      const [er, eg, eb] = pal.exploration;
      const alpha = !filtre && desPres(etat.espece) ? OPACITE_COMMUNES : 0;
      const noms = new Set();
      for (const x of [xs[0], xs[255]]) for (const y of [ys[0], ys[255]]) {
        const nom = `${Math.floor(x / B.cote)}_${Math.floor(y / B.cote)}`;
        if (blocsPresents.has(nom)) noms.add(nom);
      }
      if (!noms.size) { setTimeout(() => fini(null, tuile)); return tuile; }
      Promise.all([...noms].map((nom) => codesDe(nom).then((c) => [nom, c])))
        .then((liste) => {
          const blocs = new Map(liste);
          const ctx = tuile.getContext("2d");
          const img = ctx.createImageData(256, 256);
          for (let j = 0; j < 256; j++) {
            const by = Math.floor(ys[j] / B.cote);
            const lig = Math.floor(((by + 1) * B.cote - ys[j]) / B.pas);
            for (let i = 0; i < 256; i++) {
              const bx = Math.floor(xs[i] / B.cote);
              const codes = blocs.get(`${bx}_${by}`);
              if (!codes) continue;
              const col = Math.floor((xs[i] - bx * B.cote) / B.pas);
              const code = codes[lig * B.taille + col];
              if (code === 0) continue;
              const p = (j * 256 + i) * 4;
              if (filtre && code === RETENUE) {
                img.data[p] = er; img.data[p + 1] = eg; img.data[p + 2] = eb; img.data[p + 3] = OPACITE;
                continue;
              }
              peindre(img.data, p, code, (coords.x * 256 + i + coords.y * 256 + j) % 7 < 2, alpha);
            }
          }
          ctx.putImageData(img, 0, 0);
          fini(null, tuile);
        })
        .catch((e) => { console.error(e); fini(null, tuile); });
      return tuile;
    },
  });
  // minZoom à DETAIL - 0,5 : Leaflet crée les tuiles au zoom arrondi (10,5 → 11) mais les retire au
  // zoom exact sous minZoom ; à DETAIL, le zoom 10,5 restait vide (ni aperçu, ni détail).
  const calqueDetail = new Detail({ pane: "indice", minZoom: DETAIL - 0.5, updateWhenZooming: false, keepBuffer: 1 }).addTo(map);


  // --- Ma position ------------------------------------------------------------------
  // Demandée à l'ouverture pour choisir le département, puis montrée et suivie tant que la
  // page est visible ; un bouton recentre ou arrête. Elle ne quitte jamais l'appareil.
  const calquePosition = L.layerGroup().addTo(map);
  let suivi = null, actif = false, derniere = null, aCentrer = false, depAuto = false, depOuverture = null;

  async function departementEn(lat, lon) {
    const [x, y] = versMerc(lat, lon);
    const bx = Math.floor(x / B.cote), by = Math.floor(y / B.cote);
    const nom = `${bx}_${by}`;
    if (!blocsPresents.has(nom)) return null;
    const [commune, communes] = await Promise.all([communesBloc(nom), annexes("habitat/communes.json")]);
    const col = Math.floor((x - bx * B.cote) / B.pas), lig = Math.floor(((by + 1) * B.cote - y) / B.pas);
    const com = communes[commune[lig * B.taille + col] - 1];
    return com && deps[com.dep]?.centre ? com.dep : null;
  }

  // Une position plus floue que ça (Wi-Fi, adresse IP) ne désigne pas un département.
  const PRECISION_MAX = 5000;   // m
  const noteP = $("note-position");
  function notePosition(precedent) {
    noteP.hidden = precedent === null;
    if (precedent === null) return;
    noteP.replaceChildren(`D'après votre position : ${deps[etat.departement].nom}. `,
      el("button", { type: "button", class: "lien", onclick: () => {
        allerDepartement(precedent, true); } }, `Revenir à ${deps[precedent].nom}`));
  }

  function vue(pos) {
    const ll = L.latLng(pos.coords.latitude, pos.coords.longitude);
    const premiere = !derniere;
    derniere = ll;
    calquePosition.clearLayers();
    L.circle(ll, { radius: pos.coords.accuracy, interactive: false, color: "#1a73e8", weight: 1,
                   fillOpacity: 0.1 }).addTo(calquePosition);
    L.circleMarker(ll, { radius: 7, interactive: false, color: "#fff", weight: 3, fillColor: "#1a73e8",
                         fillOpacity: 1 }).addTo(calquePosition);
    if (aCentrer) { aCentrer = false; map.setView(ll, Math.max(map.getZoom(), 14)); }
    if (premiere && pos.coords.accuracy <= PRECISION_MAX) {
      departementEn(ll.lat, ll.lng).then((dep) => {
        // À l'ouverture, un département demandé par le lien ou choisi entre-temps l'emporte.
        if (depAuto && (depDemande || etat.departement !== depOuverture)) return;
        if (dep && dep !== etat.departement) {
          const avant = etat.departement;
          allerDepartement(dep, depAuto, !depAuto);
          if (depAuto && avant) notePosition(avant);
        }
      }).catch((err) => console.error(err));
    }
  }

  function erreurPosition(err) {
    arreter();
    if (depAuto) return;   // à l'ouverture, rien à dire : la carte garde le dernier département
    L.popup().setLatLng(map.getCenter()).setContent(err.code === err.PERMISSION_DENIED
      ? "Position refusée : le navigateur s'en souvient. Autorisez-la pour ce site dans ses " +
        "réglages (le cadenas à gauche de l'adresse, ou Réglages › Safari › Position sur iPhone)."
      : "Position introuvable pour l'instant. Réessayez à découvert.").openOn(map);
  }

  function suivre() {
    if (suivi === null) {
      suivi = navigator.geolocation.watchPosition(vue, erreurPosition,
        { enableHighAccuracy: true, timeout: 30000, maximumAge: 10000 });
    }
  }
  function pause() {
    if (suivi !== null) navigator.geolocation.clearWatch(suivi);
    suivi = null;
  }
  function arreter() {
    pause();
    actif = false;
    derniere = null;
    calquePosition.clearLayers();
    boutonPosition.classList.remove("actif");
  }
  function activer({ centrer, auto }) {
    actif = true;
    aCentrer = centrer;
    depAuto = auto;
    depOuverture = etat.departement;
    boutonPosition.classList.add("actif");
    suivre();
  }

  const boutonPosition = L.DomUtil.create("button", "bouton-position");
  boutonPosition.type = "button";
  boutonPosition.title = "Ma position";
  boutonPosition.setAttribute("aria-label", "Ma position");
  boutonPosition.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">' +
    '<circle cx="12" cy="12" r="4" fill="currentColor"/><circle cx="12" cy="12" r="8" fill="none" ' +
    'stroke="currentColor" stroke-width="2"/><path d="M12 1v4M12 19v4M1 12h4M19 12h4" stroke="currentColor" ' +
    'stroke-width="2"/></svg>';
  L.DomEvent.disableClickPropagation(boutonPosition);
  boutonPosition.addEventListener("click", () => {
    if (!navigator.geolocation) { erreurPosition({ code: 0 }); return; }
    if (!actif) { activer({ centrer: true, auto: false }); return; }
    // Déjà suivie : un appui recentre ; un appui quand la carte y est déjà centrée l'arrête.
    if (derniere && map.getCenter().distanceTo(derniere) > 30) map.setView(derniere, Math.max(map.getZoom(), 14));
    else arreter();
  });
  const Controle = L.Control.extend({
    onAdd() {
      const div = L.DomUtil.create("div", "leaflet-bar");
      div.append(boutonPosition);
      return div;
    },
  });
  new Controle({ position: "topleft" }).addTo(map);
  document.addEventListener("visibilitychange", () => {
    if (!actif) return;
    if (document.visibilityState === "visible") suivre(); else pause();
  });

  // À l'ouverture, la position est demandée (choix de l'utilisateur, 2026-10-31) pour se
  // placer d'emblée sur son département ; après un refus, plus rien : le navigateur s'en
  // souvient, et le bouton dit comment revenir dessus.
  async function positionOuverture() {
    if (!navigator.geolocation) return;
    // « Autour de moi » (carte/#autour) : la carte se centre sur la position, et dit
    // pourquoi si elle est refusée.
    if (demande.has("autour")) { activer({ centrer: true, auto: false }); return; }
    try {
      if ((await navigator.permissions?.query({ name: "geolocation" }))?.state === "denied") return;
    } catch { /* sans l'API des permissions : on demande */ }
    activer({ centrer: false, auto: true });
  }

  // Le bandeau par-dessus la carte : des données qui manquent, la saison typique (et le retour à la
  // météo du jour), les prés. Sur téléphone, une ligne (un titre court et son bouton) ; l'explication
  // se déplie au toucher.
  let chargement = true;        // la première carte du jour n'est pas encore arrivée
  function bandeau(panne = false) {
    if (panne) chargement = false;
    const z = $("bandeau-pres"), lignes = [], details = [], etroits = new Set();
    const selonLargeur = (large, etroit) => [el("span", { class: "large" }, large), el("span", { class: "etroit" }, etroit)];
    if (panne) {
      lignes.push(el("strong", {}, "Carte non chargée"), " ",
        el("button", { type: "button", class: "lien", onclick: () => rafraichirCalques() }, "Réessayer"));
      details.push("Sans réseau, seuls les espèces et les jours déjà ouverts sur cet appareil s'affichent.");
    } else if (chargement) {
      lignes.push(el("strong", {}, "Chargement de la carte du jour…"));
    } else {
      const calme = rienAujourdhui();
      if (calme) {
        const m = moisTypique(etat.espece);
        lignes.push(el("strong", {}, ...selonLargeur(`Presque rien aujourd'hui pour ${article(especes[etat.espece].de)}`,
          "Presque rien")), " ",
        el("button", { type: "button", class: "lien", onclick: () => {
          choisirTypique(m);
          $("choix-jour").querySelector("input:checked")?.focus({ preventScroll: true });
        } }, ...selonLargeur(`Voir ${MOIS[m - 1]}, un mois typique`, `Voir ${MOIS[m - 1]} typique`)));
        details.push("La carte montre aujourd'hui. Un mois typique est une moyenne de trois années, pas une prévision.");
      }
      if (etat.typique) {
        const mois = MOIS[etat.typique - 1];
        lignes.push(el("strong", {}, ...selonLargeur(`Saison typique ${MOIS_DE[etat.typique - 1]}`,
          `${mois[0].toUpperCase()}${mois.slice(1)} typique`)), " ",
        el("button", { type: "button", class: "lien", onclick: () => {
          choisirTypique(null);
          $("choix-jour").querySelector("input:checked")?.focus({ preventScroll: true });   // ce bouton disparaît
        } }, ...selonLargeur("Voir la météo du jour", "Météo du jour")));
        details.push(`L'indice moyen des jours ${MOIS_DE[etat.typique - 1]} de ${T.periode[0]} à ${T.periode[1]}, pas la météo du jour.`);
      }
      if (parDep(etat.espece)) {
        const court = etat.typique || calme ? "large" : "";      // sur téléphone, une seule chose à la fois
        if (lignes.length) lignes.push(el("span", { class: court }, " · "));
        lignes.push(el("strong", { class: court },
          ...selonLargeur(`${especes[etat.espece].nom} : par département`, "Par département, pas par forêt")));
        details.push(especes[etat.espece].par_departement);
        etroits.add(especes[etat.espece].par_departement);        // le panneau le dit déjà sur grand écran
      }
      if (desPres(etat.espece)) {
        if (lignes.length) lignes.push(" · ");
        const nom = especes[etat.espece].nom;
        lignes.push(el("strong", {}, ...selonLargeur(`${nom} : commune par commune`, etat.typique ? "par commune" : `${nom}, par commune`)));
        details.push("Les prés sont presque tous privés, la carte ne les note pas un par un. " +
          "Chaque commune prend la couleur de l'ensemble de ses prés.");
      }
    }
    const deplier = el("button", { type: "button", class: "deplier", "aria-expanded": "false",
      "aria-label": "Afficher l'explication" }, "?");
    deplier.addEventListener("click", () => {
      const ouvert = z.classList.toggle("ouvert");
      deplier.setAttribute("aria-expanded", String(ouvert));
    });
    z.classList.remove("ouvert");
    z.replaceChildren(el("span", { class: "bandeau-ligne" }, ...lignes, deplier),
      ...details.map((t) => el("span", { class: etroits.has(t) ? "bandeau-detail etroit-seul" : "bandeau-detail" }, t)));
    z.hidden = !lignes.length;
  }

  let enPanne = false;
  addEventListener("online", () => { if (enPanne) rafraichirCalques(); });    // le réseau revient
  async function rafraichirCalques() {
    bandeau();
    const k = kCarte(), demande = `${etat.espece}_${k}`;
    const [a, c] = await Promise.all([
      apercus(demande).catch((err) => { console.error(err); return null; }),
      Promise.all(Object.entries(GRILLES).map(async ([nom, G]) => [nom, await verdictsCarres(etat.espece, k, G)]))
        .then((l) => (l.length && l.every(([, v]) => v) ? Object.fromEntries(l) : null))
        .catch((err) => { console.error(err); return null; })]);
    if (demande !== `${etat.espece}_${kCarte()}`) return;   // l'utilisateur a déjà changé d'avis
    // Des données qui n'arrivent pas (sans réseau, un choix jamais ouvert) : la carte se vide et le dit,
    // plutôt que de garder les couleurs du choix d'avant sous un autre nom.
    if (!a) bandeau(true);
    enPanne = !a;
    apercu = a;
    carres = c;
    if (chargement) { chargement = false; if (a) bandeau(); }
    coteFrance = vueFrance();
    calqueApercu.redraw();
    calqueCarres.redraw();
    legende();
    calqueDetail.redraw();
    peindrePeriodes();
    noteDepartement();
    if (!etat.typique && etat.jour + 1 < carte.jours.length) apercus(`${etat.espece}_${etat.jour + 1}`).catch(() => {});
  }

  // --- Panneau --------------------------------------------------------------------
  let resume = null;    // résumés du département affiché, par espèce (null sans département, ou en panne)
  let niveauxIci = {};  // le verdict des espèces de forêt sur la zone affichée (queChercherIci)
  // « en Vendée », « dans les Landes » (pages.dans, publié dans carte.json).
  const dansDep = (d) => d.dans ?? `en ${d.nom}`;

  // Refaire une liste sans perdre le clavier : si elle avait le focus, il revient sur l'élément de même
  // `data-cle`, sinon sur le choix courant. Rendu à la page, comme avant le 2026-12-22, les flèches ne
  // passaient plus au jour suivant.
  function refaire(zone, ...enfants) {
    const actif = zone.contains(document.activeElement) ? document.activeElement : null;
    zone.replaceChildren(...enfants);
    if (!actif) return;
    const memes = [...zone.querySelectorAll("[data-cle]")].filter((n) => n.dataset.cle === actif.dataset.cle);
    (memes[0] ?? zone.querySelector("input:checked, .choisi"))?.focus({ preventScroll: true });
  }

  function choixDepartement() {
    const s = $("choix-departement");
    if (!s.options.length) {
      // Par numéro, la Corse (2A, 2B) à la place du 20.
      const cle = (code) => code.replace(/^2([AB])$/, "20$1");
      const tri = carte.departements.filter((d) => d.centre).sort((a, b) => cle(a.code).localeCompare(cle(b.code)));
      s.append(el("option", { value: "" }, "Choisir un département…"));
      for (const d of tri) s.append(el("option", { value: d.code }, `${d.code} – ${d.nom}`));
      s.addEventListener("change", () => { if (s.value) allerDepartement(s.value, true); });
    }
    if (etat.departement) s.querySelector('option[value=""]')?.remove();
    s.value = etat.departement ?? "";
  }

  // Les résumés d'un département ; sans eux (réseau coupé), la carte marche encore et le verdict le dit.
  async function lireResume(code) {
    try { return await resumes(code); } catch (err) { console.error(err); return null; }
  }

  // `memoriser` : faux pour un département venu de la position, jamais choisi par l'utilisateur.
  async function allerDepartement(code, centrer, memoriser = true) {
    etat.departement = code;
    try { majDepartementChoisi(); } catch { /* contours pas encore installés : ils le tracent en arrivant */ }
    if (memoriser) { ecrire(CLE_DEPARTEMENT, code); notePosition(null); }
    const d = deps[code];
    if (centrer && d.bornes) {
      map.fitBounds([[d.bornes[0], d.bornes[1]], [d.bornes[2], d.bornes[3]]]);
      if (feuille.etroit()) feuille.poser("bas");
    }
    if (centrer) onglet("departement");
    const r = await lireResume(code);
    if (etat.departement !== code) return;       // un autre choisi entre-temps
    resume = r;
    panneau();
  }

  // L'espèce : le bouton du panneau (son dessin, son nom, son verdict dans le département, nommé) ouvre
  // la liste illustrée, en saison d'abord, au verdict du département pour le jour choisi. Sans
  // département, la liste dit celui de la zone affichée, comme « Que chercher ici ? », et le bouton aucun.
  const icone = (code, taille = 40) => el("img", { class: "icone", src: `img/especes/${code}.svg`, alt: "",
    width: String(taille), height: String(taille) });
  function choixEspeces() {
    const e = especes[etat.espece];
    const d = deps[etat.departement], jour = carte.jours[etat.jour];
    const niveauDe = (code) => (d ? resume?.[code]?.[etat.jour]?.niveau : niveauxIci[code]) ?? -1;
    const n0 = d ? niveauDe(e.code) : -1;
    $("choix-espece-icone").src = `img/especes/${e.code}.svg`;
    // Le jour et le lieu du verdict, même quand la carte montre un mois de la saison typique.
    $("choix-espece-verdict").hidden = n0 < 0;
    $("choix-espece-ou").textContent = n0 < 0 ? "" : `${jourCourt(jour.date, aujourdhui)}, ${d.nom}`;
    $("choix-espece-nom").textContent = e.nom;
    $("choix-espece-niv").textContent = n0 < 0 ? "" : (d && resume?.[e.code]?.[etat.jour]?.court) || mot(e.code, n0);
    $("choix-espece-niv").className = `niv n${n0 < 0 ? "x" : n0}`;
    $("dialogue-especes-sous-titre").textContent = d ? `Les conditions ${dansDep(d)}, ${jour.libelle}`
      : `Les conditions dans la zone affichée, ${libelleCarte()}`;
    const lignes = carte.especes.map((x, rang) => ({ x, rang, n: niveauDe(x.code) }));
    const groupe = (titre, liste) => liste.length ? [el("h3", {}, titre), ...liste.map(({ x, n }) => el("button", {
      type: "button", class: `espece-choix${x.code === etat.espece ? " choisi" : ""}${n === 0 ? " hors" : ""}`,
      "data-cle": x.code, "aria-pressed": String(x.code === etat.espece),
      onclick: () => { $("dialogue-especes").close(); choisirEspece(x.code); },
    }, icone(x.code), el("span", { class: "nom" }, el("strong", {}, x.nom), el("em", {}, x.latin),
      desPres(x.code) ? el("span", { class: "milieu" }, "des prés, par commune") : ""),
    el("span", { class: `niv n${n < 0 ? "x" : n}` }, n < 0 ? "—" : (d && resume?.[x.code]?.[etat.jour]?.court) || mot(x.code, n))))] : [];
    const enSaison = lignes.filter((l) => l.n !== 0).sort((a, b) => b.n - a.n || a.rang - b.rang);
    refaire($("liste-especes"), ...groupe("En saison", enSaison), ...groupe("Hors saison", lignes.filter((l) => l.n === 0)));
  }
  $("choix-espece-bouton").addEventListener("click", () => {
    $("dialogue-especes").showModal();
    $("liste-especes").querySelector(".choisi")?.focus();
  });
  $("dialogue-especes-fermer").addEventListener("click", () => $("dialogue-especes").close());
  $("dialogue-especes").addEventListener("click", (ev) => {      // un clic à côté de la liste la ferme
    if (ev.target === ev.currentTarget) ev.currentTarget.close();
  });

  function choisirEspece(code) {
    etat.espece = code;
    ecrire(CLE_ESPECE, code);
    evenement(`espece-${code}`);
    tout();
  }

  // La saison typique : un mois (1-12), ou null pour revenir à la météo du jour.
  function choisirTypique(mois) {
    etat.typique = mois;
    if (mois) evenement("saison-typique");
    tout();
  }

  function choixJours() {
    const zone = $("choix-jour");
    const choix = carte.jours.map((j, k) => {
      const input = el("input", { type: "radio", name: "jour", value: String(k) });
      input.checked = !etat.typique && k === etat.jour;
      input.addEventListener("change", () => { etat.jour = k; etat.typique = null; tout(); });
      const d = new Date(`${j.date}T12:00:00`);
      return el("label", { title: j.libelle, class: j.date === aujourdhui ? "auj" : "" }, input,
        el("span", { "aria-hidden": "true" }, d.toLocaleDateString("fr-FR", { weekday: "short" })),
        el("b", { "aria-hidden": "true" }, String(d.getDate())), el("span", { class: "lecteur" }, jourCourt(j.date, aujourdhui)));
    });
    // La saison typique : un choix de plus, puis le mois (sans table, rien : un export d'avant).
    const t = T?.especes?.[etat.espece];
    if (t) {
      const input = el("input", { type: "radio", name: "jour", value: "typique" });
      input.checked = Boolean(etat.typique);
      input.addEventListener("change", () => choisirTypique(moisTypique(etat.espece)));
      choix.push(el("label", { class: "typique", title: "L'indice moyen de chaque mois, sur trois années passées" }, input, "Saison typique"));
    }
    refaire(zone, ...choix);
    $("gratuit-jours").hidden = Boolean(etat.typique) || !(carte.jours[etat.jour].date > aujourdhui);
    const mois = $("choix-mois");
    mois.hidden = !(t && etat.typique);
    if (!mois.hidden) {
      const s = $("choix-mois-liste");
      if (!s.options.length) {
        MOIS.forEach((m, k) => s.append(el("option", { value: String(k + 1) }, m[0].toUpperCase() + m.slice(1))));
        s.addEventListener("change", () => choisirTypique(Number(s.value)));
      }
      s.value = String(etat.typique);
      $("choix-mois-texte").textContent = `Moyenne ${T.periode[0]}-${T.periode[1]}, pas une prévision.`;
    }
  }

  function fiche() {
    const e = especes[etat.espece];
    const dep = deps[etat.departement];
    const lat = dep?.centre?.[0] ?? communs.latitude_ref;
    // Dates de la saison à la latitude du département (loi de Hopkins, comme le calcul).
    const date = (mmjj) => {
      const [m, j] = mmjj.split("-").map(Number);
      const sens = m <= 6 ? 1 : m >= 8 ? -1 : 0;
      const d = new Date(Date.UTC(2026, m - 1, j) + Math.round(sens * communs.hopkins_jours * (lat - communs.latitude_ref)) * 864e5);
      return dateCourte(`${d.getUTCMonth() + 1}-${d.getUTCDate()}`);
    };
    const corps = [
      el("p", {}, e.description),
      el("p", {}, el("strong", {}, dep ? `Saison (${dep.nom}) : ` : "Saison : "),
        `surtout du ${date(e.saison[1])} au ${date(e.saison[2])}. `, el("strong", {}, "Milieu : "), e.habitat_texte),
    ];
    if (e.repere) corps.push(el("p", {}, el("strong", {}, "Repère de terrain : "), e.repere));
    if (e.confusions) corps.push(el("p", { class: "confusions" }, el("strong", {}, "Confusions possibles : "), e.confusions));
    if (e.avertissement) corps.push(el("p", {}, el("strong", {}, e.avertissement)));
    corps.push(el("p", { class: "muet" }, "Ce portrait ne suffit jamais pour identifier un champignon."));
    const photo = el("img", { class: "photo-fiche", src: `img/especes/${e.code}.jpg`, alt: e.nom, loading: "lazy" });
    photo.addEventListener("error", () => { photo.src = `img/especes/${e.code}.svg`; }, { once: true });
    $("fiche").replaceChildren(
      el("h2", {}, e.nom, " ", el("span", { class: "latin" }, e.latin)), photo, ...corps,
      el("p", {}, el("a", { href: `especes/${e.code.replaceAll("_", "-")}/` }, "La fiche complète : saison, milieux, sosies, vérification")));
  }

  // La semaine du département : le niveau de chaque espèce, jour par jour (celui du verdict).
  // Un clic affiche l'espèce et le jour sur la carte.
  function semaine() {
    const tete = el("tr", {}, el("th", { scope: "col" }, el("span", { class: "lecteur" }, "Espèce")), ...carte.jours.map((j, k) => {
      const d = new Date(`${j.date}T12:00:00`);
      const classes = [k === etat.jour ? "actuel" : "", [0, 6].includes(d.getDay()) ? "we" : ""].filter(Boolean);
      return el("th", { scope: "col", title: j.libelle, class: classes.join(" ") },
        d.toLocaleDateString("fr-FR", { weekday: "short" }), el("br"), String(d.getDate()));
    }));
    const lignes = carte.especes.map((e) => el("tr", {}, el("th", desPres(e.code)
      ? { scope: "row", class: "pre", title: "Espèce des prés : ses prés, sans carte fine" } : { scope: "row" }, e.nom),
      ...carte.jours.map((j, k) => {
        const r = resume?.[e.code]?.[k];
        const texte = `${e.nom}, ${j.libelle} : ${r ? r.verdict.toLowerCase() : "pas de forêt calculée"}`;
        const choisi = e.code === etat.espece && k === etat.jour;
        return el("td", {}, el("button", {
          type: "button", class: `niveau n${r ? r.niveau : "x"}${choisi ? " choisi" : ""}`,
          "data-cle": `${e.code} ${k}`, title: texte, "aria-label": texte,
          onclick: () => { etat.jour = k; choisirEspece(e.code); },
        }, r?.niveau === 0 ? "–" : ""));
      })));
    refaire($("semaine"), el("thead", {}, tete), el("tbody", {}, ...lignes));
    const d = deps[etat.departement];
    const page = d?.page ?? `departements/${etat.departement}.html`;      // carte.json : l'adresse de sa page
    $("lien-departement").replaceChildren(...(d ? [
      el("a", { href: page }, `La semaine ${dansDep(d)}, sur une page à part`), " · ",
      el("button", { type: "button", class: "lien", onclick: (ev) => partager(
        { titre: `Champignons ${dansDep(d)} : les conditions de la semaine`, url: new URL(page, document.baseURI).href },
        ev.currentTarget) }, "Partager"),
    ] : []));
    sortie(d);
  }

  // « Vous êtes allé aux champignons ? » (audit du 2026-12-20) : un clic anonyme par département et
  // par visite de la carte, l'événement sortie-<panier|bredouille>-<département> ; rien de gardé.
  const sorties = new Set();
  function sortie(d) {
    const bloc = $("sortie");
    if (!d) { bloc.hidden = true; return; }
    bloc.hidden = false;
    if (sorties.has(d.code)) {
      bloc.replaceChildren(el("p", { class: "muet" }, "Merci, c'est noté."));
      return;
    }
    const repondre = (r) => () => {
      evenement(`sortie-${r}-${d.code}`);
      sorties.add(d.code);
      bloc.replaceChildren(el("p", { class: "muet" },
        r === "panier" ? "Merci ! Faites contrôler la récolte avant de la cuisiner." : "Merci, c'est noté."));
    };
    bloc.replaceChildren(
      el("p", {}, el("strong", {}, `Vous êtes allé aux champignons ${dansDep(d)} cette semaine ?`)),
      el("p", { class: "actions" },
        el("button", { type: "button", class: "bouton", onclick: repondre("panier") }, "Panier"),
        el("button", { type: "button", class: "bouton", onclick: repondre("bredouille") }, "Bredouille")),
      el("p", { class: "muet" }, "Un clic anonyme, compté sans rien d'autre : il dit si la carte aide."));
  }

  // Pourquoi la morille ne s'affiche pas comme les autres, et où la chercher : en tête du panneau.
  function noteDepartement() {
    const e = especes[etat.espece], z = $("note-departement");
    z.hidden = !parDep(e.code);
    if (z.hidden) return;
    z.replaceChildren(el("p", {}, e.par_departement, " ",
      el("a", { href: "methode.html#par-departement" }, "La méthode")),
      el("details", {}, el("summary", {}, "Où regarder, et le sosie à connaître"),
        el("ul", {}, ...(e.ou_regarder ?? []).map((t) => el("li", {}, t))),
        el("p", { class: "confusions" }, e.confusions)));
  }

  function classement() {
    if (parDep(etat.espece)) {
      const oui = Object.entries(periodeAffichee()).filter(([c, n]) => n === 3 && deps[c]?.centre).map(([c]) => c).sort();
      refaire($("classement"), ...(oui.length ? oui.map((c) => el("li", {}, el("button", {
        type: "button", "data-cle": c, onclick: () => allerDepartement(c, true),
      }, `${deps[c].nom} (${c})`))) : [el("li", { class: "muet" }, "Nulle part ce jour-là.")]));
      return;
    }
    const S = carte.niveaux;
    const liste = carte.classement[etat.espece][etat.jour].filter((c) => c.part_bon >= S.endroits)
      .sort((a, b) => b.part_bon - a.part_bon).slice(0, 8);
    refaire($("classement"), ...(liste.length ? liste.map((c) => el("li", {}, el("button", {
      type: "button", "data-cle": c.dep, onclick: () => allerDepartement(c.dep, true),
    }, `${deps[c.dep]?.nom ?? c.dep} (${c.dep})`, el("span", { class: "cl" }, mot(etat.espece, c.part_bon >= S.bon ? 4 : 3)))))
      : [el("li", { class: "muet" }, "Nulle part aux bonnes conditions ce jour-là.")]));
  }

  function verdict() {
    const e = especes[etat.espece];
    const d = deps[etat.departement];
    $("verdict-jour").textContent = d ? `${e.nom}, ${carte.jours[etat.jour].libelle} — ${d.nom}` : "";
    $("du-departement").hidden = !d || !resume;        // la semaine, les altitudes, les communes
    for (const id of ["section-tranches", "section-communes"]) $(id).hidden = parDep(etat.espece);
    const r = resume?.[etat.espece]?.[etat.jour];
    if (!r) {
      $("verdict-titre").textContent = !d ? "Quel département ?"
        : !resume ? "Les conditions de ce département n'ont pas pu se charger."
          : desPres(etat.espece) ? "Pas de pré calculé dans ce département." : "Pas de forêt calculée dans ce département.";
      $("verdict-texte").replaceChildren(...(d ? [] : [el("p", {}, "Choisissez-le dans la liste, ou touchez la " +
        "cible sur la carte pour partir de votre position. Son verdict et sa semaine s'affichent ici.")]));
      $("tranches").replaceChildren();
      $("communes").replaceChildren();
      return;
    }
    $("verdict-titre").textContent = r.verdict;
    $("verdict-texte").replaceChildren(...r.phrases.map((p) => el("p", {}, p)));
    const f = (carte.fiabilite || {})[etat.espece];
    if (f) {
      $("verdict-texte").append(el("p", { class: `fiabilite ${f.sens}` }, `${f.texte} `,
        el("a", { href: "validation.html" }, "Détails")));
    }

    const tr = $("tranches");
    tr.replaceChildren();
    const max = Math.max(0.4, ...r.tranches.map((t) => t.indice));
    const best = r.meilleure_tranche;
    for (const t of r.tranches.slice().reverse()) {
      const estBest = best && t.de === best[0];
      tr.append(el("div", { class: "tranche" + (estBest ? " meilleure" : ""),
        title: `${fr.format(t.km2)} km² de forêt, sol à ${fr1.format(t.sol)} °C en moyenne` },
        `${fr.format(t.de)}–${fr.format(t.a)} m`,
        el("div", { class: "barre-fond" }, el("div", { class: "barre", style: `width:${(t.indice / max) * 100}%` })),
        el("span", { class: "val" }, fr2.format(t.indice))));
    }

    const ul = $("communes");
    ul.replaceChildren();
    if (!r.communes.length || r.niveau === 0) ul.append(el("li", { class: "muet" }, "Aucune commune ne se détache."));
    for (const c of r.niveau === 0 ? [] : r.communes) {
      ul.append(el("li", {}, el("button", { type: "button", onclick: () => allerA(c.centre) },
        c.nom, el("span", { class: "cl" }, carte.classes[c.classe].nom))));
    }
  }

  // Que chercher ici ? Les espèces classées pour la zone affichée (ici.js), au verdict des
  // départements ; une zone plus petite qu'un pixel de 9,2 km prend le pixel qui la contient.
  let tourIci = 0;
  async function queChercherIci() {
    const V = carte.vue;
    if (!V) return;
    const moi = ++tourIci, k = kCarte();
    let v = null;
    try { v = await vues(k); } catch (err) { console.error(err); }
    if (moi !== tourIci) return;
    if (!v) {                                      // ni la zone ni le jour d'avant sous un nouveau nom
      niveauxIci = {};
      $("ici-texte").textContent = "";
      refaire($("ici"), el("li", { class: "muet" }, "Les conditions de cette zone n'ont pas pu se charger."));
      return;
    }
    const b = map.getBounds(), pas = g.pas * V.facteur;
    const [xo, ys] = versMerc(b.getSouth(), b.getWest());
    const [xe, yn] = versMerc(b.getNorth(), b.getEast());
    const zone = { c0: Math.floor((xo - g.x0) / pas), c1: Math.floor((xe - g.x0) / pas),
                   l0: Math.floor((g.y1 - yn) / pas), l1: Math.floor((g.y1 - ys) / pas) };
    const { surface, parts } = partsZone(v, V, zone);
    const lat = map.getCenter().lat, jour = jourDe(k);
    const liste = V.especes.filter((code) => especes[code]).map((code) => ({ code, ...parts[code],
      n: niveauZone(facteurSaison(especes[code], jour, lat, communs), parts[code].bon, parts[code].moyen, carte.niveaux) }))
      .map((x) => (parDep(x.code) ? { ...x, n: niveauPeriode(x.n) } : x))
      .sort((a, b) => b.n - a.n || b.bon - a.bon || b.moyen - a.moyen);
    niveauxIci = surface ? Object.fromEntries(liste.map((x) => [x.code, x.n])) : {};
    if (!etat.departement) choixEspeces();         // la liste des espèces dit alors la zone affichée
    const ol = $("ici");
    const petite = (zone.c1 - zone.c0 + 1) * (zone.l1 - zone.l0 + 1) <= 4;
    $("ici-texte").textContent = surface ? `Dans les forêts de la zone affichée${petite ? " et autour (9 km)" : ""}, ` +
      `${typiqueDe(k) ? libelleCarte() : carte.jours[k].libelle}, au même verdict que les départements. Un clic choisit l'espèce.` : "";
    refaire(ol, ...(surface ? liste.map((x) => el("li", {}, el("button", {
      type: "button", class: x.code === etat.espece ? "choisi" : "", "data-cle": x.code,
      "aria-pressed": String(x.code === etat.espece), onclick: () => choisirEspece(x.code),
    }, el("span", { class: "nom" }, icone(x.code, 26), el("span", { class: `pastille n${x.n}` }), especes[x.code].nom),
    el("span", { class: "cl" }, mot(x.code, x.n)))))
      : [el("li", { class: "muet" }, "Pas de forêt calculée dans la zone affichée.")]));
  }
  let attenteIci = null;
  map.on("moveend", () => { clearTimeout(attenteIci); attenteIci = setTimeout(queChercherIci, 250); });

  function allerA(centre) {
    map.setView(centre, 13);
    if (feuille.etroit()) feuille.poser("bas");
  }

  // « Afficher » : masque les classes basses (mots de la carte, jamais un pourcentage).
  const choixClasse = $("classe-min");
  if (choixClasse) {
    for (let k = 1; k < carte.classes.length; k++) {
      choixClasse.append(el("option", { value: String(k) },
        k === 1 ? "Toutes les classes" : k === carte.classes.length - 1 ? `${carte.classes[k].nom} seulement` : `${carte.classes[k].nom} et plus`));
    }
    choixClasse.addEventListener("change", () => {
      classeMin = Number(choixClasse.value);
      remplirTable();
      calqueApercu.redraw();
      calqueDetail.redraw();
      legende();
    });
  }

  function legende() {
    const z = $("legende");
    const compacte = $("legende-carte");
    z.replaceChildren();
    compacte?.replaceChildren();
    const marque = (pastille, nom) => compacte?.append(el("span", {}, pastille, nom));
    if (parDep(etat.espece)) {
      for (const n of [3, 1, 0]) {
        const nom = COURT_PERIODE[n];
        z.append(el("div", {}, el("span", { class: `pastille n${n}` }), nom[0].toUpperCase() + nom.slice(1)));
        marque(el("span", { class: `pastille n${n}` }), nom);
      }
      z.append(el("p", { class: "muet" }, "Un verdict par département, sur sa seule météo : jamais forêt par forêt."));
      return;
    }
    if (vueFrance()) {
      for (const n of [4, 3, 2, 1, 0]) {
        z.append(el("div", {}, el("span", { class: `pastille n${n}` }), NIVEAU_COURT[n][0].toUpperCase() + NIVEAU_COURT[n].slice(1)));
        marque(el("span", { class: `pastille n${n}` }), NIVEAU_COURT[n]);
      }
      z.append(el("div", {}, el("span", { class: "pastille vide" }), "Sans couleur : trop peu de forêt dans le carré"));
      z.append(el("p", { class: "muet" }, `Vue France : chaque carré d'environ ${kmCarre(GRILLES[grilleCarres()])} km au verdict des départements ` +
        `(« favorable » dès ${Math.round(carte.niveaux.bon * 100)} % de sa forêt à l'indice bon ou mieux). Zoomez pour l'indice, forêt par forêt.`));
      return;
    }
    for (let k = carte.classes.length - 1; k >= classeMin; k--) {
      const c = pal.classes[k];
      const bas = carte.classes[k - 1].seuil;
      z.append(el("div", {}, el("span", { class: "pastille", style: `background:rgb(${c.join(",")})` }),
        `${carte.classes[k].nom} (${fr2.format(bas)} et plus)`));
      marque(el("span", { class: "pastille", style: `background:rgb(${c.join(",")})` }), carte.classes[k].nom);
    }
    z.append(el("div", {}, el("span", { class: "pastille hachure" }),
      "Zone protégée : réglementation propre, pas d'indice"));
    z.append(el("div", {}, el("span", { class: "pastille vide" }),
      "Sans couleur : indice très faible, ou hors forêt"));
    z.append(el("p", { class: "muet" }, `En vue régionale, chaque pixel d'environ 1 km prend la meilleure forêt qu'il ` +
      "contient ; zoomez pour voir " +
      (!modeFin() ? "les zones de 250 m (l'habitat le plus favorable de chacune)."
        : Z ? "les zones de 250 m, puis, de plus près, les cases de 50 m." : "les cases de 50 m.")));
  }

  // Venu par un lien d'accès : une annonce en tête du panneau (visible sur la feuille repliée),
  // qui s'efface d'elle-même une fois les cases de 50 m à l'écran.
  function annoncerLien() {
    if (!parLien) return;
    const z = $("annonce-fine");
    const fermer = () => { z.hidden = true; map.off("zoomend", vu); };
    const vu = () => { if (Math.round(map.getZoom()) >= FIN) fermer(); };
    z.replaceChildren({
      ouverte: "Carte fine ouverte sur cet appareil : zoomez sur une forêt, de près elle passe aux cases de 50 m.",
      refuse: "Ce lien n'ouvre plus la carte fine : il est incomplet, ou le mot de passe a changé depuis. " +
        "Demandez un nouveau lien.",
      absente: "La carte fine n'est pas publiée en ce moment : la carte montre des zones de 250 m.",
    }[parLien], " ", el("button", { type: "button", class: "lien", onclick: fermer }, "OK"));
    z.hidden = false;
    if (parLien === "ouverte") map.on("zoomend", vu);
  }

  // La carte fine : le mot de passe (ou le lien d'accès) donne la clé, gardée sur l'appareil ; la
  // carte passe des zones de 250 m aux cases de 50 m. Une fois ouverte, elle envoie le lien
  // d'accès à un proche. « Revenir aux zones » oublie la clé.
  function installerFine() {
    annoncerLien();
    if (!Z || !carte.fine) return;          // pas de carte fine publiée, ou essai sur le poste
    $("fine").hidden = false;
    const afficher = () => {
      $("fine-etat").textContent = cleFine
        ? "De près, la carte passe aux cases de 50 m sur cet appareil. La clé y reste gardée : le mot de passe " +
          "ne se redemande pas."
        : "La carte montre des zones de 250 m. Avec le mot de passe, elle passe aux cases de 50 m, sur cet appareil.";
      $("fine-form").hidden = Boolean(cleFine);
      $("fine-lien").hidden = !cleFine;
      $("fine-oublier").hidden = !cleFine;
    };
    const basculer = () => {
      if (!modeFin() && etat.filtre) { etat.filtre = null; $("explorer-actif").checked = false; }
      afficher();
      legende();
      calqueDetail.redraw();
      afficherCase();
    };
    $("fine-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const bouton = $("fine-form").querySelector("button");
      bouton.disabled = true;
      $("fine-message").textContent = "Vérification…";
      try {
        const { brut, id } = await deriver($("fine-mot").value, carte.fine);
        if (id !== carte.fine.id) {
          $("fine-message").textContent = "Ce n'est pas le bon mot de passe.";
          return;
        }
        await ouvrirFine(brut);
        evenement("carte-fine-par-mot-de-passe");
        $("fine-mot").value = "";
        $("fine-message").textContent = "";
        basculer();
      } catch (err) {
        console.error(err);
        $("fine-message").textContent = "Le déverrouillage n'a pas pu se faire dans ce navigateur.";
      } finally {
        bouton.disabled = false;
      }
    });
    $("fine-envoyer").addEventListener("click", (ev) => {
      evenement("lien-acces-envoye");
      partager({ titre: "Champimétéo, la carte fine",
        url: lienAcces(location.origin + location.pathname, brutFine) }, ev.currentTarget);
    });
    $("fine-oublier").addEventListener("click", () => {
      if (!confirm("Revenir aux zones de 250 m sur cet appareil ? Les cases de 50 m redemanderont le mot de passe " +
        "ou le lien d'accès.")) return;
      cleFine = null;
      brutFine = null;
      oublier();
      basculer();
    });
    afficher();
  }

  function antipoison() {
    const c = map.getCenter();
    const [ville, , , tel] = CENTRES_ANTIPOISON.reduce((m, v) =>
      (Math.hypot(v[1] - c.lat, (v[2] - c.lng) * 0.7) < Math.hypot(m[1] - c.lat, (m[2] - c.lng) * 0.7) ? v : m));
    $("antipoison").textContent = `centre antipoison le plus proche (${ville}) : ${tel}`;
  }
  map.on("moveend", antipoison);
  // Déplacer la carte replie la feuille : la carte d'abord.
  map.on("dragstart", () => { if (feuille.etroit() && feuille.etat() !== "bas") feuille.poser("bas"); });

  // --- Fenêtre d'une case ---------------------------------------------------------
  // Sur ordinateur, une fenêtre au-dessus de la case ; sur téléphone, la feuille du bas, à
  // mi-hauteur, et un cercle sur la case. Changer d'espèce ou de jour la recalcule.
  const calqueCase = L.layerGroup().addTo(map);
  map.on("click", (ev) => {
    if (parDep(etat.espece) && !etat.filtre) {       // un clic choisit le département, jamais une case
      departementEn(ev.latlng.lat, ev.latlng.lng).then((dep) => { if (dep) allerDepartement(dep, false); onglet("departement"); })
        .catch((err) => console.error(err));
      if (feuille.etroit()) feuille.poser("milieu");
      return;
    }
    if (map.getZoom() < DETAIL) { map.setView(ev.latlng, DETAIL + 1); return; }
    const [x, y] = versMerc(ev.latlng.lat, ev.latlng.lng);
    if (!blocsPresents.has(`${Math.floor(x / B.cote)}_${Math.floor(y / B.cote)}`)) return;
    if (feuille.etroit()) {
      caseCourante = { ll: ev.latlng, popup: null };
      calqueCase.clearLayers();
      L.circleMarker(ev.latlng, { radius: 10, color: "#1d1b17", weight: 3, fill: false, interactive: false }).addTo(calqueCase);
      remplirCase("Chargement…");
      feuille.poser("milieu");
      $("panneau").scrollTop = 0;
      // La case reste visible au-dessus de la feuille.
      const yCase = map.latLngToContainerPoint(ev.latlng).y, libre = innerHeight - feuille.hauteur("milieu");
      if (yCase > libre - 40) map.panBy([0, yCase - libre / 2]);
    } else {
      const z = $("bandeau-pres"), haut = z.hidden ? 0 : z.getBoundingClientRect().bottom - $("carte").getBoundingClientRect().top;
      caseCourante = { ll: ev.latlng, popup: L.popup({ maxWidth: 300, autoPanPaddingTopLeft: L.point(12, haut + 12) })
        .setLatLng(ev.latlng).setContent("Chargement…").openOn(map) };
    }
    afficherCase();
  });
  // Au clavier : Entrée sur la carte ouvre ce qui est au centre.
  $("carte").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && ev.target === $("carte")) { ev.preventDefault(); map.fire("click", { latlng: map.getCenter() }); }
  });
  map.on("popupclose", (ev) => { if (ev.popup === caseCourante?.popup) caseCourante = null; });
  // La fenêtre suit ce que montre la carte : franchir FIN (carte fine) passe de la zone à la case.
  let casesVues = casesA(Math.round(map.getZoom()));
  map.on("zoomend", () => {
    const v = casesA(Math.round(map.getZoom()));
    if (v !== casesVues) { casesVues = v; afficherCase(); }
  });

  async function afficherCase() {
    const c = caseCourante;
    if (!c) return;
    const montrer = (contenu) => { if (caseCourante === c) (c.popup ? c.popup.setContent(contenu) : remplirCase(contenu)); };
    const [x, y] = versMerc(c.ll.lat, c.ll.lng);
    const bx = Math.floor(x / B.cote), by = Math.floor(y / B.cote);
    const nom = `${bx}_${by}`;
    const i = Math.floor(((by + 1) * B.cote - y) / B.pas) * B.taille + Math.floor((x - bx * B.cote) / B.pas);
    try {
      // La saison typique : la météo moyenne du mois remplace celle du jour (les prés ont leurs communes).
      const tv = etat.typique && !desPres(etat.espece) ? await typiques(`${etat.espece}_${etat.typique}`) : null;
      if (desPres(etat.espece)) {
        const [commune, table, communes] = await Promise.all([
          communesBloc(nom), tablesCommunes(`${etat.espece}_${kCarte()}`), annexes("habitat/communes.json")]);
        montrer(fenetreCommune(commune[i], table[commune[i]], communes, c.ll));
        return;
      }
      if (!casesA(Math.round(map.getZoom()))) {
        const [z, m, cc, communes, infos] = await Promise.all([zonesBloc(nom), meteos(nom), couchesC(nom),
          annexes("habitat/communes.json"), annexes("habitat/blocs.json")]);
        montrer(fenetreZone(z, m, cc, i, communes, infos.blocs[nom], c.ll, tv));
        return;
      }
      const [h, m, communes, zones] = await Promise.all([
        habitats(nom), meteos(nom), annexes("habitat/communes.json"), annexes("habitat/blocs.json")]);
      montrer(fenetre(h, m, i, communes, zones.blocs[nom], c.ll, tv));
    } catch (err) {
      console.error(err);
      montrer("Les détails de cette case n'ont pas pu se charger.");
    }
  }

  function remplirCase(contenu) {
    const zone = $("case");
    zone.replaceChildren(el("button", { type: "button", class: "fermer", "aria-label": "Fermer la case",
      onclick: fermerCase }, "×"), contenu);
    zone.hidden = false;
  }

  function fermerCase() {
    caseCourante = null;
    calqueCase.clearLayers();
    $("case").hidden = true;
    $("case").replaceChildren();
    feuille.poser("bas");
  }

  // La fenêtre d'une case, en tuiles : l'indice sur 100 et sa classe, ce qui le retient, puis
  // chaque facteur, la propriété de la forêt et les actions (y aller, noter, Géoportail).
  // Une case (ou une zone) à la saison typique : son habitat × la météo moyenne du mois à son altitude.
  function evaluerTypique(e, cas, tv) {
    const zone = cas.habitat !== undefined;
    const args = [e, cas.essence, cas.ouverte, cas.roche, cas.altitude, cas.pente, cas.lat, communs, cas.ph ?? 0,
      cas.relief ?? null];
    const habitat = zone ? cas.habitat : facteurHabitat(...args);
    const meteo = meteoTypique(tv, T, cas.lat, cas.lon, cas.altitude);
    return { habitat, parts: zone ? null : partsHabitat(...args), meteo, indice: habitat * meteo };
  }
  const raisonTypique = (r) => [`Habitat ${Math.round(r.habitat * 100)} /100, météo moyenne `,
    `${MOIS_DE[etat.typique - 1]} ${Math.round(r.meteo * 100)} /100 à cette altitude (${T.periode[0]}-${T.periode[1]}).`];
  const tuileTypique = (tuile, r) => tuile("Météo typique", `${Math.round(r.meteo * 100)} /100`,
    `moyenne des jours ${MOIS_DE[etat.typique - 1]}, ${T.periode[0]}-${T.periode[1]} : saison, pluie, sol et gel`, r.meteo);

  // En tête d'une case : de quelle espèce et de quel jour parle son indice.
  const quoi = () => el("p", { class: "case-quoi" }, `${especes[etat.espece].nom} · ${etat.typique
    ? `en ${MOIS[etat.typique - 1]}, d'habitude` : jourCourt(carte.jours[etat.jour].date, aujourdhui).toLowerCase()}`);

  function fenetre(h, meteo, i, communes, infoBloc, ll, tv = null) {
    const e = especes[etat.espece];
    const com = communes[h.commune[i] - 1];
    const div = el("div", { class: "case-fenetre" });
    if (!com) {
      div.append(el("p", {}, "Hors de France : pas d'indice."));
      return div;
    }
    div.append(quoi(), el("h4", {}, `${com.nom} (${com.dep})`));
    if (h.protege[i]) {
      div.append(...messageProtege(infoBloc, h.protege[i]));
      return div;
    }
    const f = h.foret.indexOf(i);
    if (f < 0) {
      div.append(el("p", {}, h.urbain[i] && h.essence[i]
        ? "Bois en zone urbanisée (parc, quartier, zone d'activités) : pas d'indice."
        : "Hors forêt : pas d'indice."), el("p", { class: "actions-case" }, carnet.bouton(ll)));
      return div;
    }
    const k = h.cases;
    const cas = { essence: k.essence[f], ouverte: k.ouverte[f], roche: k.roche[f], altitude: k.altitude[f],
                  pente: k.pente[f], ensoleillement: k.ensoleillement[f], lat: k.lat[f], lon: k.lon[f], ph: k.ph[f],
                  relief: k.relief[f] };
    const jour = jourDe(etat.jour);
    const r = tv ? evaluerTypique(e, cas, tv) : evaluer(e, cas, meteo, jour, communs);
    div.append(score(r.indice));
    div.append(el("p", { class: "raison" }, ...(tv ? raisonTypique(r) : raison(e, r, cas, jour))));
    div.append(el("p", { class: `statut ${k.public[f] ? "public" : "prive"}` },
      el("strong", {}, k.public[f] ? "Forêt publique" : "Forêt probablement privée"),
      k.public[f] ? " : cueillette permise jusqu'à 5 litres, sauf règle locale plus stricte. "
        : " : les champignons sont au propriétaire, il faut son accord. ",
      el("a", { href: "avant-de-partir.html#proprietaire" }, "Les règles")));
    div.append(liensItineraire(ll.lat, ll.lng));
    div.append(actionsCase(ll, com));

    const p = r.parts;
    const affinite = (v) => `affinité ${v >= 0.8 ? "élevée" : v >= 0.5 ? "moyenne" : "faible"}`;
    const { tuiles, tuile } = fabriqueTuiles();
    tuile("Forêt", `${leg.essences[cas.essence]}${cas.ouverte ? ", ouverte" : ""}`, affinite(p.essence),
      p.essence * p.ouverte);
    tuile("Sol", p.parLePh ? `pH ${fr1.format(cas.ph / 10)}` : leg.roches[cas.roche],
      p.parLePh ? `${affinite(p.sol)} ; pH estimé, roche ${leg.roches[cas.roche].toLowerCase()}`
        : `${affinite(p.sol)}${cas.ph > 0 ? ` ; pH estimé ${fr1.format(cas.ph / 10)}` : ""}`, p.sol);
    const basse = p.plancher !== null && cas.altitude < p.plancher;      // une espèce de montagne
    tuile("Altitude", `${fr.format(cas.altitude)} m`, p.altitude >= 1
      ? (p.plancher !== null ? `pleine de ${fr.format(p.plancher)} à ${fr.format(p.plafond)} m ici`
        : `pleine jusqu'à ${fr.format(p.plafond)} m ici`)
      : basse ? (p.altitude > 0 ? "un peu basse pour l'espèce" : "trop basse pour l'espèce")
        : p.altitude > 0 ? "près de son plafond" : "au-dessus de son plafond", p.altitude);
    tuile("Exposition", leg.orientations[k.orientation[f]], `pente ${fr.format(cas.pente)}°`, p.pente);
    tuile("Relief", cas.relief > communs.relief[1] ? "Crête ou bosse" : cas.relief < -communs.relief[1] ? "Creux, vallon" : "Replat ou versant",
      `${fr.format(Math.round(cas.relief))} m par rapport aux alentours`, p.relief);
    if (tv) tuileTypique(tuile, r); else tuilesMeteo(tuile, e, r, jour, cas.lat);
    div.append(detailCase(tuiles, tv ? `Indice ${e.de}, ${libelleCarte()}. Case de 50 m ; météo ERA5 à 0,25°.`
      : `Indice ${e.de}, ${carte.jours[etat.jour].libelle}. Case de 50 m ; météo AROME à 2,5 km.`));
    return div;
  }

  // La pluie, le sol, le gel et la saison : les mêmes tuiles pour une case et pour une zone.
  function tuilesMeteo(tuile, e, r, jour, lat) {
    const [, p1] = e.pluie_mm;
    const [, s1, s2] = e.sol;
    const [jmin, jmax] = e.pluie_jours;
    tuile("Pluie", `${fr.format(r.pluie)} mm`, `entre ${jmax} et ${jmin} jours avant ; pleine pousse dès ${fr.format(p1)} mm`,
      r.facteurs.pluie);
    if (e.episode !== false) {
      tuile("Grosse pluie", `${fr.format(r.episode)} mm`, `le plus en ${communs.episode[0]} jours de suite ; ` +
        `pleine pousse dès ${fr.format(communs.episode[2])} mm`, r.facteurs.episode);
    }
    tuile("Sol, 7 jours", `${fr1.format(r.tSol)} °C`, r.tSol < s1 ? `trop froid : il faut ${fr.format(s1)} °C`
      : r.tSol > s2 ? `trop chaud : au-delà de ${fr.format(s2)} °C` : `de ${fr.format(s1)} à ${fr.format(s2)} °C : bien`,
      r.facteurs.sol);
    tuile("Gel", r.gel ? `${r.gel} jour${r.gel > 1 ? "s" : ""}` : "Aucun", "sur les 7 derniers jours", r.facteurs.gel);
    const [, b, c] = datesSaison(e, jour.annee, lat, communs);
    tuile("Saison", phaseSaison(e, r.saison, jour, lat), `plein du ${jourEnMots(b)} au ${jourEnMots(c)} ici`, r.saison);
  }

  // Le détail des facteurs, replié : la fenêtre reste petite et ne déplace pas la carte.
  function detailCase(tuiles, note) {
    const detail = el("details", { class: "detail-case" }, el("summary", {}, "Le détail : forêt, sol, pluie…"), tuiles,
      el("p", { class: "muet" }, note));
    detail.open = detailOuvert;
    detail.addEventListener("toggle", () => {
      detailOuvert = detail.open;
      caseCourante?.popup?.update();      // la fenêtre grandit vers le haut : rester dans la carte
    });
    return detail;
  }

  function messageProtege(infoBloc, n) {
    const z = infoBloc?.protections?.[n - 1];
    return [el("p", {}, `${z ? `${z.nature} « ${z.nom} »` : "Zone protégée"}. Ces espaces ont leur propre ` +
      "réglementation, souvent plus stricte sur la cueillette : renseignez-vous avant d'y ramasser quoi que ce soit. " +
      "Le site n'y calcule pas d'indice."), el("p", {}, el("a", { href: "avant-de-partir.html#zones-protegees" }, "Les règles"))];
  }

  function fabriqueTuiles() {
    const qualite = (v) => (v >= 0.8 ? "ok" : v >= 0.5 ? "moyen" : "ko");
    const tuiles = el("div", { class: "tuiles" });
    const tuile = (titre, valeur, note, v) => tuiles.append(el("div", { class: `tuile ${qualite(v)}` },
      el("span", { class: "t" }, titre), el("strong", {}, valeur), el("span", { class: "n" }, note)));
    return { tuiles, tuile };
  }

  function score(v) {
    const kc = classeDe(v, carte.classes);
    return el("div", { class: "score" },
      el("span", { class: "score-valeur" }, String(Math.round(v * 100)), el("small", {}, " /100")),
      el("span", { class: "score-classe" }, carte.classes[kc].nom), jauge(v));
  }

  function actionsCase(ll, com) {
    const actions = el("p", { class: "actions-case" }, carnet.bouton(ll), " · ", el("a", {
      href: `https://www.geoportail.gouv.fr/carte?c=${ll.lng.toFixed(5)},${ll.lat.toFixed(5)}&z=16&permalink=yes`,
      target: "_blank", rel: "noopener",
    }, "Géoportail (IGN)"));
    if (com.dep !== etat.departement && deps[com.dep]) {
      actions.append(" · ", el("button", { type: "button", class: "lien", onclick: () => allerDepartement(com.dep, false) },
        `Résumé : ${deps[com.dep].nom}`));
    }
    return actions;
  }

  // La fenêtre d'une zone de 250 m (carte publique) : son indice, ce qui le retient, la météo.
  // L'habitat est le plus favorable de la zone ; ni essence, ni roche, ni pente : c'est la carte fine.
  function fenetreZone(z, meteo, cc, i, communes, infoBloc, ll, tv = null) {
    const e = especes[etat.espece];
    const com = communes[cc.commune[i] - 1];
    const div = el("div", { class: "case-fenetre" });
    if (!com) {
      div.append(el("p", {}, "Hors de France : pas d'indice."));
      return div;
    }
    div.append(quoi(), el("h4", {}, `${com.nom} (${com.dep})`));
    const zi = zoneDe(Math.floor(i / B.taille), i % B.taille), f = z.rang[zi];
    if (cc.protege[i] && (z.drapeaux[zi] & 4)) {
      div.append(...messageProtege(infoBloc, cc.protege[i]));
      return div;
    }
    if (f < 0) {
      div.append(el("p", {}, "Pas de forêt dans cette zone de 250 m : pas d'indice."),
        el("p", { class: "actions-case" }, carnet.bouton(ll)));
      return div;
    }
    const k = z.cases;
    const cas = { habitat: k.habitat[e.code][f], altitude: k.altitude[f], ensoleillement: k.ensoleillement[f],
                  lat: k.lat[f], lon: k.lon[f] };
    const jour = jourDe(etat.jour);
    const r = tv ? evaluerTypique(e, cas, tv) : evaluer(e, cas, meteo, jour, communs);
    div.append(score(r.indice));
    div.append(el("p", { class: "raison" }, ...(tv ? raisonTypique(r) : raison(e, r, cas, jour))));
    const publique = z.drapeaux[zi] & 2;
    div.append(el("p", { class: `statut ${publique ? "public" : "prive"}` },
      el("strong", {}, publique ? "Surtout des forêts publiques" : "Surtout des forêts privées"),
      publique ? " : cueillette permise jusqu'à 5 litres, sauf règle locale plus stricte. "
        : " : les champignons sont au propriétaire, il faut son accord. ",
      el("a", { href: "avant-de-partir.html#proprietaire" }, "Les règles")));
    div.append(liensItineraire(ll.lat, ll.lng));
    div.append(actionsCase(ll, com));
    const { tuiles, tuile } = fabriqueTuiles();
    tuile("Habitat", `${Math.round(r.habitat * 100)} /100`, "forêt, sol, altitude et pente des meilleurs bois de la zone",
      r.habitat);
    tuile("Altitude", `${fr.format(cas.altitude)} m`, "moyenne des forêts de la zone", 1);
    if (tv) tuileTypique(tuile, r); else tuilesMeteo(tuile, e, r, jour, cas.lat);
    div.append(detailCase(tuiles, `Indice ${e.de}, ${libelleCarte()}. Zone de 250 m : l'habitat le ` +
      `plus favorable de la zone, la météo à son altitude moyenne (${tv ? "ERA5 à 0,25°" : "AROME à 2,5 km"}).` +
      (!carte.fine ? "" : cleFine ? " Zoomez pour les cases de 50 m." : " Les cases de 50 m : carte fine, dans Mes outils.")));
    return div;
  }

  // Une espèce des prés : la commune touchée et l'indice moyen de ses prés, jamais un pré.
  function fenetreCommune(n, code, communes, ll) {
    const e = especes[etat.espece];
    const com = communes[n - 1];
    const div = el("div", { class: "case-fenetre" });
    if (!com) {
      div.append(el("p", {}, "Hors de France : pas d'indice."));
      return div;
    }
    div.append(quoi(), el("h4", {}, `${com.nom} (${com.dep})`));
    if (code > carte.echelle) {
      div.append(el("p", {}, `Trop peu de prés dans cette commune pour noter les conditions ${e.de}.`),
        el("p", { class: "actions-case" }, carnet.bouton(ll)));
      return div;
    }
    const v = code / carte.echelle, kc = classeDe(v, carte.classes);
    div.append(el("div", { class: "score" },
      el("span", { class: "score-valeur" }, String(Math.round(v * 100)), el("small", {}, " /100")),
      el("span", { class: "score-classe" }, carte.classes[kc].nom), jauge(v)));
    div.append(el("p", { class: "muet score-jour" }, `Indice moyen des prés de la commune, pour ${article(e.de)}, ` +
      `${libelleCarte()}`));
    div.append(el("p", {}, "Les prés sont presque tous privés : la carte ne les note pas un par un. Dans un pré, " +
      "les champignons appartiennent au propriétaire, il faut son accord. ",
      el("a", { href: "avant-de-partir.html#proprietaire" }, "Les règles")));
    div.append(el("p", { class: "actions-case" }, carnet.bouton(ll)));
    return div;
  }

  // L'indice sur 100 et sa place parmi les classes (seuils fixes) : 45 n'est pas « moyen », c'est « bon ».
  function jauge(v) {
    const z = el("div", { class: "jauge", role: "img", "aria-label": `${Math.round(v * 100)} sur 100` });
    let bas = 0;
    carte.classes.forEach((c, k) => {
      const haut = Math.min(c.seuil, 1);
      z.append(el("span", { style: `width:${(haut - bas) * 100}%${k ? `;background:rgb(${pal.classes[k].join(",")})` : ""}` }));
      bas = haut;
    });
    z.append(el("i", { style: `left:${Math.min(v, 1) * 100}%` }));
    return z;
  }

  function phaseSaison(e, s, jour, lat) {
    if (s >= 1) return "Pleine saison";
    if (s <= 0) return "Hors saison";
    // Avant ou après le milieu du plein de la saison (celle de l'an passé compte en janvier).
    const [, b, c] = datesSaison(e, jour.annee, lat, communs);
    const avant = jour.num < (b + c) / 2 && jour.num > datesSaison(e, jour.annee - 1, lat, communs)[3];
    return avant ? "Début de saison" : "Fin de saison";
  }

  // Ce qui retient l'indice : les facteurs sous 0,7, du plus bas au plus haut, deux au plus.
  function raison(e, r, cas, jour) {
    const p = r.parts;
    const [, p1] = e.pluie_mm;
    const [, s1, s2] = e.sol;
    const [jmin, jmax] = e.pluie_jours;
    const ph = fr1.format(cas.ph / 10);
    const habitat = !p ? [[r.habitat, `l'habitat de la zone (forêt, sol, altitude), ${r.habitat < 0.5 ? "peu" : "moyennement"} favorable`]] : [
      [p.essence, `la forêt (${leg.essences[cas.essence].toLowerCase()}), ${p.essence < 0.5 ? "peu" : "moyennement"} favorable`],
      [p.ouverte, "une forêt ouverte, au couvert clairsemé"],
      [p.sol, p.parLePh ? `le sol, pH ${ph} : ${cas.ph / 10 < e.ph[1] ? "trop acide" : "pas assez acide"}`
        : `la roche (${leg.roches[cas.roche].toLowerCase()})`],
      [p.altitude, p.plancher !== null && cas.altitude < p.plancher
        ? `l'altitude, trop basse (pleine dès ${fr.format(p.plancher)} m ici)`
        : p.altitude > 0 ? `l'altitude, près de son plafond (${fr.format(p.plafond)} m ici)`
          : "l'altitude, au-dessus de son plafond"],
      [p.pente, `la pente (${fr.format(cas.pente)}°)`],
      [p.relief, "une crête ou une bosse, au sol vite sec"]];
    const facteurs = [
      ...habitat,
      [r.saison, phaseSaison(e, r.saison, jour, cas.lat).toLowerCase()],
      [r.facteurs.pluie, `la pluie : ${fr.format(r.pluie)} mm entre ${jmax} et ${jmin} jours avant, ` +
        `il en faut ${fr.format(p1)} pour une pleine pousse`],
      [r.facteurs.episode, `pas de grosse pluie récente (${fr.format(r.episode)} mm en ${communs.episode[0]} jours au plus, ` +
        `il en faut ${fr.format(communs.episode[2])})`],
      [r.facteurs.sol, r.tSol < s1 ? `le sol, trop froid (${fr1.format(r.tSol)} °C sur 7 jours, il faut ${fr.format(s1)} °C)`
        : `le sol, trop chaud (${fr1.format(r.tSol)} °C sur 7 jours, au-delà de ${fr.format(s2)} °C)`],
      [r.facteurs.gel, `le gel (${r.gel} jour${r.gel > 1 ? "s" : ""} sur les 7 derniers)`],
    ].sort((a, b) => a[0] - b[0]);
    const limitent = facteurs.filter(([v]) => v < 0.7).slice(0, 2).map(([, t]) => t);
    if (limitent.length) return [el("strong", {}, "Ce qui limite : "), `${limitent.join(" ; ")}.`];
    if (r.indice >= carte.classes[2].seuil) return [el("strong", {}, "Tout est réuni : "),
      "forêt, sol, pluie et température conviennent."];
    return [el("strong", {}, "Rien ne bloque, "), `mais des facteurs moyens se cumulent : ${facteurs.slice(0, 2).map(([, t]) => t).join(" ; ")}.`];
  }

  function panneau() {
    choixDepartement();
    choixEspeces();
    fiche();
    classement();
    verdict();
    semaine();
  }

  // --- Explorer les forêts ----------------------------------------------------------
  // Les critères du mode exploration, cochés dans le panneau ; « Partir de l'espèce » coche ce
  // que ses règles jugent favorable (affinité ≥ 0,8, plafond d'altitude à la latitude).
  function installerExploration() {
    const leg = carte.legendes;
    const cases = (zone, legende, cles) => $(zone).replaceChildren(...cles.map((k) =>
      el("label", { class: "case" }, el("input", { type: "checkbox", value: k, checked: "" }), legende[k])));
    cases("explorer-essences", leg.essences, Object.keys(leg.essences).filter((k) => k !== "0"));
    cases("explorer-roches", leg.roches, Object.keys(leg.roches));
    cases("explorer-orientations", leg.orientations, Object.keys(leg.orientations));
    const coches = (zone) => [...$(zone).querySelectorAll("input:checked")].map((x) => Number(x.value));
    const message = () => {
      $("explorer-message").textContent = etat.filtre && map.getZoom() < DETAIL
        ? "Rapprochez-vous : les forêts retenues s'affichent case par case, de près." : "";
    };
    function appliquer() {
      if ($("explorer-actif").checked && !modeFin()) {     // case par case : c'est la carte fine
        $("explorer-actif").checked = false;
        $("explorer-message").textContent = carte.fine
          ? "L'exploration montre les forêts case par case : elle demande la carte fine (mot de passe, plus haut)."
          : "L'exploration montre les forêts case par case : elle n'est pas disponible sur la carte publique.";
        return;
      }
      etat.filtre = $("explorer-actif").checked ? {
        essences: coches("explorer-essences"), roches: coches("explorer-roches"),
        orientations: coches("explorer-orientations"),
        altitude: [Number($("explorer-alt-min").value) || 0, Number($("explorer-alt-max").value) || 5000],
        publique: $("explorer-public").checked,
      } : null;
      message();
      calqueApercu.redraw();
      calqueDetail.redraw();
      peindrePeriodes();
    }
    $("explorer").addEventListener("change", appliquer);
    map.on("zoomend", message);
    $("explorer-espece").addEventListener("click", () => {
      const e = especes[etat.espece];
      if (desPres(e.code)) {
        $("explorer-message").textContent = "L'exploration ne porte que sur les forêts : choisissez une espèce de forêt.";
        return;
      }
      const lat = deps[etat.departement]?.centre?.[0] ?? communs.latitude_ref;
      for (const x of $("explorer-essences").querySelectorAll("input")) x.checked = (e.essences[x.value] ?? 0) >= 0.8;
      for (const x of $("explorer-roches").querySelectorAll("input")) x.checked = (e.roches[x.value] ?? 0) >= 0.8;
      const monte = communs.hopkins_metres * (communs.latitude_ref - lat);
      $("explorer-alt-min").value = e.plancher[1] > 0 ? Math.max(0, Math.round(e.plancher[1] + monte)) : 0;
      $("explorer-alt-max").value = Math.round(e.altitude[0] + monte);
      $("explorer-actif").checked = true;
      appliquer();
    });
  }

  // Forêts publiques seulement : de près (la vue large ne distingue pas les forêts publiques).
  function installerPubliques() {
    const message = () => {
      $("publiques-message").textContent = etat.publiques && map.getZoom() < DETAIL ? "(de près seulement)" : "";
    };
    $("publiques").addEventListener("change", (ev) => {
      etat.publiques = ev.target.checked;
      message();
      calqueDetail.redraw();
    });
    map.on("zoomend", message);
  }

  // Les onglets du panneau : un seul visible ; flèches gauche et droite d'un onglet à l'autre.
  const ONGLETS = ["ici", "departement", "espece", "outils"];
  function onglet(nom) {
    for (const o of ONGLETS) {
      const choisi = o === nom;
      $(`tab-${o}`).setAttribute("aria-selected", String(choisi));
      $(`tab-${o}`).tabIndex = choisi ? 0 : -1;
      $(`onglet-${o}`).hidden = !choisi;
    }
  }
  for (const o of ONGLETS) {
    $(`tab-${o}`).addEventListener("click", () => onglet(o));
    $(`tab-${o}`).addEventListener("keydown", (ev) => {
      const pas = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
      if (!pas) return;
      const suivant = ONGLETS[(ONGLETS.indexOf(o) + pas + ONGLETS.length) % ONGLETS.length];
      onglet(suivant);
      $(`tab-${suivant}`).focus();
    });
  }

  function tout() {
    choixJours();
    panneau();
    queChercherIci();
    if (parDep(etat.espece) && caseCourante) { map.closePopup(); fermerCase(); }
    afficherCase();
    noteDepartement();
    if (feuille.etat() === "bas") feuille.poser("bas");      // les choix ont pu changer de hauteur
    rafraichirCalques();
  }

  // Sans département, une espèce se place d'après les douze départements où elle va le mieux
  // (carte.classement) : ceux aux bonnes conditions, puis par endroits, puis l'indice.
  function placeeEnFrance(code) {
    const c = carte.classement[code]?.[jourDepart] ?? [], S = carte.niveaux;
    const compte = (seuil) => c.filter((d) => d.part_bon >= seuil).length;
    return compte(S.bon) * 1e4 + compte(S.endroits) * 100 + c.reduce((s, d) => s + d.indice, 0);
  }

  const carnet = installerCarnet({
    map, especes, ordre: carte.especes.map((e) => e.code), especeChoisie: () => etat.espece,
    lieuEn: async (lat, lon) => {
      const [x, y] = versMerc(lat, lon);
      const bx = Math.floor(x / B.cote), by = Math.floor(y / B.cote);
      if (!blocsPresents.has(`${bx}_${by}`)) return null;
      const [commune, communes] = await Promise.all([communesBloc(`${bx}_${by}`), annexes("habitat/communes.json")]);
      const col = Math.floor((x - bx * B.cote) / B.pas), lig = Math.floor(((by + 1) * B.cote - y) / B.pas);
      return communes[commune[lig * B.taille + col] - 1]?.nom ?? null;
    },
    aller: (lat, lon) => {
      map.closePopup();
      map.setView([lat, lon], 15);
      if (feuille.etroit()) feuille.poser("bas");
    },
  });
  installerHorsLigne({ carte, departements: deps, choisi: () => etat.departement, fineOuverte: () => cleFine !== null });

  legende();
  installerFine();
  installerExploration();
  installerPubliques();
  antipoison();
  if (etat.departement) resume = await lireResume(etat.departement);
  if (!lire(CLE_ESPECE) && !especes[demande.get("espece")]) {   // première visite : la mieux placée
    const placee = etat.departement ? (code) => resume?.[code]?.[jourDepart]?.niveau ?? 0 : placeeEnFrance;
    etat.espece = carte.especes.filter((e) => !desPres(e.code)).sort((a, b) => placee(b.code) - placee(a.code))[0].code;
  }
  if (depDemande) onglet("departement");
  // « La saison typique de … sur la carte » (pages des départements) : jour=typique, ou typique-10.
  const veut = /^typique(?:-(\d+))?$/.exec(demande.get("jour") ?? "");
  if (veut && T?.especes?.[etat.espece]) etat.typique = Number(veut[1]) || moisTypique(etat.espece);
  tout();
  // Première visite : l'écran d'accueil (un seul), puis la demande de position (elle attend la
  // fermeture). « Revoir la présentation » ouvre la visite complète.
  const guide = installerGuide($("guide"), { etroit: feuille.etroit });
  $("revoir-guide").addEventListener("click", () => guide.ouvrir({ visite: true }));
  if (guide.premiereVisite()) {
    $("guide").addEventListener("close", positionOuverture, { once: true });
    guide.ouvrir();
  } else {
    positionOuverture();
  }
  const genere = new Date(carte.genere_le);
  $("calcule-le").textContent = `Calculé le ${genere.toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Paris" })}.`;
  $("maj").textContent = `Calculée le ${genere.toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short", timeZone: "Europe/Paris" })}.`
    + (carte.blocs_manquants ? ` Habitat en cours de construction : ${carte.blocs_manquants} carrés de 25 km encore vides.` : "");
}

const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
  "septembre", "octobre", "novembre", "décembre"];
const MOIS_DE = MOIS.map((m) => (/^[ao]/.test(m) ? `d'${m}` : `de ${m}`));

// « du cèpe » → « le cèpe », « de la girolle » → « la girolle » (pages.article).
const article = (de) => de.replace(/^du /, "le ").replace(/^de (?=la |l')/, "");

function dateCourte(mmjj) {
  const [m, j] = mmjj.split("-").map(Number);
  return `${j === 1 ? "1er" : j} ${MOIS[m - 1]}`;
}

function jourEnMots(num) {
  const d = new Date(Math.round(num) * 864e5);
  return `${d.getUTCDate() === 1 ? "1er" : d.getUTCDate()} ${MOIS[d.getUTCMonth()]}`;
}

function dateLongue(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
}

function jourCourt(iso, aujourdhui) {
  if (iso === aujourdhui) return "Aujourd'hui";
  const d = new Date(`${iso}T12:00:00`);
  const a = new Date(`${aujourdhui}T12:00:00`);
  if (Math.round((d - a) / 864e5) === 1) return "Demain";
  return d.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric" });
}

// Installer l'appli : le bouton du navigateur quand il en propose un (Chrome, Android), la marche
// à suivre sur iPhone, rien une fois installée.
function proposerInstallation() {
  const zone = $("installer");
  if (matchMedia("(display-mode: standalone)").matches || navigator.standalone) return;
  const pourquoi = " : sur l'écran d'accueil, en plein écran, utilisable sans réseau en forêt.";
  window.addEventListener("beforeinstallprompt", (ev) => {
    ev.preventDefault();
    zone.replaceChildren(el("button", { type: "button", class: "lien", onclick: async () => {
      await ev.prompt();
      zone.hidden = true;
    } }, "Installer l'application"), pourquoi);
    zone.hidden = false;
  });
  if (/iPhone|iPad/.test(navigator.userAgent)) {
    zone.textContent = "Sur iPhone : bouton Partager, puis « Sur l'écran d'accueil »" + pourquoi +
      "";
    zone.hidden = false;
  }
}

// L'appli hors ligne (sw.js) : la carte s'ouvre ensuite sans réseau, avec les dernières données.
navigator.serviceWorker?.register("sw.js").catch((err) => console.error(err));
proposerInstallation();

// Les données ne sont pas arrivées (réseau coupé) : le dire sur la carte, pas dans un onglet fermé.
demarrer().catch((err) => {
  console.error(err);
  $("bandeau-pres").replaceChildren(el("strong", {}, "La carte n'a pas pu se charger."), " Vérifiez votre connexion. ",
    el("button", { type: "button", class: "lien", onclick: () => location.reload() }, "Réessayer"));
  $("bandeau-pres").hidden = false;
  document.body.classList.add("en-panne");      // style.css : le panneau ne garde que ses avertissements
  addEventListener("online", () => location.reload(), { once: true });
});
