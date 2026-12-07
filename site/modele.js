// Le calcul de l'indice dans le navigateur : la traduction exacte de champi/modele.py et de
// la voie rapide de champi/export.py (Calcul.entrees). Les seuils viennent de especes.json,
// jamais d'ici. tests/test_modele_js.py vérifie l'égalité avec Python sur des cas tirés au sort.

export function trapeze(x, a, b, c, d) {
  const m = Math.min(Math.max((x - a) / Math.max(b - a, 1e-6), 0), 1);
  const s = Math.min(Math.max((d - x) / Math.max(d - c, 1e-6), 0), 1);
  return Math.min(m, s);
}

export function montee(x, a, b) {
  return Math.min(Math.max((x - a) / Math.max(b - a, 1e-6), 0), 1);
}

// Jours depuis le 1er janvier 1970 (UTC) : seules les différences comptent.
export function jourNum(annee, mois, jour) {
  return Date.UTC(annee, mois - 1, jour) / 86400000;
}

export function decalageJours(mmjj, lat, c) {
  const mois = Number(mmjj.slice(0, 2));
  const sens = mois <= 6 ? 1 : mois >= 8 ? -1 : 0;
  return sens * c.hopkins_jours * (lat - c.latitude_ref);
}

export function datesSaison(esp, annee, lat, c) {
  return esp.saison.map((s) => jourNum(annee, Number(s.slice(0, 2)), Number(s.slice(3, 5))) + decalageJours(s, lat, c));
}

// `jour` : { annee, num } ; la saison de l'année précédente compte aussi (débord sur janvier).
export function facteurSaison(esp, jour, lat, c) {
  let f = 0;
  for (const annee of [jour.annee - 1, jour.annee]) {
    const [a, b, cc, d] = datesSaison(esp, annee, lat, c).map((v) => v - jour.num);
    f = Math.max(f, trapeze(0, a, b, cc, d));
  }
  return f;
}

export function plafondAltitude(esp, lat, c) {
  const monte = c.hopkins_metres * (c.latitude_ref - lat);
  return [esp.altitude[0] + monte, esp.altitude[1] + monte];
}

// Le plafond, et le plancher d'une espèce de montagne (esp.plancher), qui monte vers le sud lui aussi.
export function facteurAltitude(esp, altitude, lat, c) {
  const [plein, nul] = plafondAltitude(esp, lat, c);
  let f = Math.min(Math.max((nul - altitude) / (nul - plein), 0), 1);
  if (esp.plancher[1] > 0) {
    const monte = c.hopkins_metres * (c.latitude_ref - lat);
    const bas = esp.plancher[0] + monte, haut = esp.plancher[1] + monte;
    f *= Math.min(Math.max((altitude - bas) / (haut - bas), 0), 1);
  }
  return f;
}

export function facteurPente(pente, c) {
  const [debut, fin, plancher] = c.pente;
  const baisse = (pente - debut) / (fin - debut) * (1 - plancher);
  return Math.min(Math.max(1 - baisse, plancher), 1);
}

// pH du sol (× 10, 0 = inconnu) : trapèze relevé d'un plancher.
export function facteurPh(esp, ph) {
  const [a, b, cc, d] = esp.ph;
  return esp.ph_plancher + (1 - esp.ph_plancher) * trapeze(ph / 10, a, b, cc, d);
}

// Crêtes et hauts de versant : la hauteur de la case au-dessus de son voisinage (positionRelief).
export function facteurRelief(relief, c) {
  const [, debut, fin, plancher] = c.relief;
  const baisse = (relief - debut) / (fin - debut) * (1 - plancher);
  return Math.min(Math.max(1 - baisse, plancher), 1);
}

// La hauteur (m) de chaque case d'un bloc (altitudes à plat, n × n) au-dessus de la moyenne de son
// voisinage carré (c.relief[0] cases de chaque côté, coupé au bord) : modele.position_relief.
export function positionRelief(alt, n, c) {
  const r = c.relief[0], s = new Float64Array((n + 1) * (n + 1));
  for (let i = 0; i < n; i++) {
    let ligne = 0;
    for (let j = 0; j < n; j++) {
      ligne += alt[i * n + j];
      s[(i + 1) * (n + 1) + j + 1] = s[i * (n + 1) + j + 1] + ligne;
    }
  }
  const sortie = new Float32Array(n * n);
  for (let i = 0; i < n; i++) {
    const l0 = Math.max(i - r, 0), l1 = Math.min(i + r + 1, n);
    for (let j = 0; j < n; j++) {
      const c0 = Math.max(j - r, 0), c1 = Math.min(j + r + 1, n);
      const somme = s[l1 * (n + 1) + c1] - s[l0 * (n + 1) + c1] - s[l1 * (n + 1) + c0] + s[l0 * (n + 1) + c0];
      sortie[i * n + j] = alt[i * n + j] - somme / ((l1 - l0) * (c1 - c0));
    }
  }
  return sortie;
}

// Pour une espèce qui le demande (esp.sol_ph), le pH remplace la roche là où il est connu.
// relief : la hauteur au-dessus du voisinage (null : ignoré).
export function facteurHabitat(esp, essence, ouverte, roche, altitude, pente, lat, c, ph = 0, relief = null) {
  const sol = esp.sol_ph && ph > 0 ? facteurPh(esp, ph) : (esp.roches[roche] ?? 0);
  let f = (esp.essences[essence] ?? 0) * sol;
  f *= facteurAltitude(esp, altitude, lat, c);
  f *= facteurPente(pente, c);
  if (relief !== null) f *= facteurRelief(relief, c);
  return ouverte ? f * c.foret_ouverte : f;
}

// Les facteurs de l'habitat d'une case, un par un, pour dire lequel limite (fenêtre d'une case).
// Leur produit, dans cet ordre, est facteurHabitat : tests/test_modele_js.py le vérifie.
export function partsHabitat(esp, essence, ouverte, roche, altitude, pente, lat, c, ph = 0, relief = null) {
  const parLePh = Boolean(esp.sol_ph && ph > 0);
  const [plein] = plafondAltitude(esp, lat, c);
  return {
    essence: esp.essences[essence] ?? 0,
    sol: parLePh ? facteurPh(esp, ph) : (esp.roches[roche] ?? 0),
    altitude: facteurAltitude(esp, altitude, lat, c),
    pente: facteurPente(pente, c),
    relief: relief === null ? 1 : facteurRelief(relief, c),
    ouverte: ouverte ? c.foret_ouverte : 1,
    parLePh, plafond: plein,
    plancher: esp.plancher[1] > 0 ? esp.plancher[1] + c.hopkins_metres * (c.latitude_ref - lat) : null,
  };
}

export function pluieEfficace(pluie, ensoleillement, c) {
  return pluie * (1 - c.secheresse_sud * ensoleillement);
}

export function temperatureLocale(tMer, altitude, gradient, ensoleillement = 0, soleil = 0) {
  return tMer - gradient * altitude + soleil * ensoleillement;
}

// episode : le plus gros épisode de pluie de la fenêtre (mm) ; son facteur suit c.episode.
export function facteursMeteo(esp, pluie, tSol, gel, episode, c) {
  return {
    pluie: montee(pluie, ...esp.pluie_mm),
    episode: esp.episode === false ? 1 : montee(episode, c.episode[1], c.episode[2]),
    sol: trapeze(tSol, ...esp.sol),
    gel: Math.pow(esp.gel, gel),
  };
}

// Interpolation bilinéaire sur une grille régulière (lat et lon croissantes), comme
// champi.meteo.Interpolateur : renvoie une fonction champ → valeur au point.
export function interpolateur(lats, lons, lat, lon) {
  const fi = (lat - lats[0]) / (lats[1] - lats[0]);
  const fj = (lon - lons[0]) / (lons[1] - lons[0]);
  const i0 = Math.min(Math.max(Math.floor(fi), 0), lats.length - 2);
  const j0 = Math.min(Math.max(Math.floor(fj), 0), lons.length - 2);
  const wi = Math.min(Math.max(fi - i0, 0), 1);
  const wj = Math.min(Math.max(fj - j0, 0), 1);
  const n = lons.length;
  const p00 = i0 * n + j0, p10 = p00 + n, p01 = p00 + 1, p11 = p10 + 1;
  return (champ) => (champ[p00] * (1 - wi) + champ[p10] * wi) * (1 - wj)
                  + (champ[p01] * (1 - wi) + champ[p11] * wi) * wj;
}

// --- Un bloc entier (la carte) ---------------------------------------------------
// Même calcul qu'`evaluer`, organisé pour des centaines de milliers de cases : les poids
// d'interpolation se calculent une fois par bloc, le gel une fois par jour.

// cases : tableaux de même longueur (lat, lon, altitude, ensoleillement, pente, essence,
// ouverte, roche, et ph s'il est connu) ; meteo : { lats, lons, champ(nom) }. Les zones de 250 m
// de la carte publique (champi/zones.py) donnent leur habitat tout fait, par espèce :
// cases.habitat[code] remplace alors essence, roche, altitude et pente.
export function preparer(cases, meteo) {
  const n = cases.lat.length;
  const p00 = new Int32Array(n), wi = new Float64Array(n), wj = new Float64Array(n);
  const { lats, lons } = meteo;
  const nl = lons.length;
  for (let i = 0; i < n; i++) {
    const fi = (cases.lat[i] - lats[0]) / (lats[1] - lats[0]);
    const fj = (cases.lon[i] - lons[0]) / (lons[1] - lons[0]);
    const i0 = Math.min(Math.max(Math.floor(fi), 0), lats.length - 2);
    const j0 = Math.min(Math.max(Math.floor(fj), 0), lons.length - 2);
    p00[i] = i0 * nl + j0;
    wi[i] = Math.min(Math.max(fi - i0, 0), 1);
    wj[i] = Math.min(Math.max(fj - j0, 0), 1);
  }
  return { cases, n, nl, p00, wi, wj, gel: new Map() };
}

function interpoler(prep, champ) {
  const { n, nl, p00, wi, wj } = prep;
  const v = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const a = p00[i], b = a + nl;
    v[i] = (champ[a] * (1 - wi[i]) + champ[b] * wi[i]) * (1 - wj[i])
         + (champ[a + 1] * (1 - wi[i]) + champ[b + 1] * wi[i]) * wj[i];
  }
  return v;
}

function gele(prep, meteo, d, c) {
  if (!prep.gel.has(d)) {
    const t = interpoler(prep, meteo.champ(`tmin_${d}`));
    const g = new Uint8Array(prep.n);
    for (let i = 0; i < prep.n; i++) g[i] = temperatureLocale(t[i], prep.cases.altitude[i], c.gradient_air) < c.gel_seuil ? 1 : 0;
    prep.gel.set(d, g);
  }
  return prep.gel.get(d);
}

// Indice de chaque case du bloc pour une espèce et un jour.
export function indices(esp, prep, meteo, jour, c) {
  const k = prep.cases;
  const [jmin, jmax] = esp.pluie_jours;
  const pluie = interpoler(prep, meteo.champ(`pluie_${jmin}_${jmax}_${jour.k}`));
  const episode = interpoler(prep, meteo.champ(`episode_${jmin}_${jmax}_${jour.k}`));
  const tsol = interpoler(prep, meteo.champ(`tsol_${jour.k}`));
  const geles = [];
  for (let d = jour.k - 6; d <= jour.k; d++) geles.push(gele(prep, meteo, d, c));
  const saisons = new Map();      // la saison ne dépend que de la latitude
  const sortie = new Float32Array(prep.n);
  for (let i = 0; i < prep.n; i++) {
    const h = k.habitat ? k.habitat[esp.code][i]
      : facteurHabitat(esp, k.essence[i], k.ouverte[i], k.roche[i], k.altitude[i], k.pente[i], k.lat[i], c,
                       k.ph ? k.ph[i] : 0, k.relief ? k.relief[i] : null);
    if (h === 0) continue;
    let s = saisons.get(k.lat[i]);
    if (s === undefined) { s = facteurSaison(esp, jour, k.lat[i], c); saisons.set(k.lat[i], s); }
    if (s === 0) continue;
    let gel = 0;
    for (const g of geles) gel += g[i];
    const f = facteursMeteo(esp, pluieEfficace(pluie[i], k.ensoleillement[i], c),
      temperatureLocale(tsol[i], k.altitude[i], c.gradient_sol, k.ensoleillement[i], c.soleil_sol), gel, episode[i], c);
    sortie[i] = h * s * f.pluie * f.episode * f.sol * f.gel;
  }
  return sortie;
}

// Une case : ses facteurs et son indice, pour l'espèce et le jour donnés.
//   cas : { essence, ouverte, roche, altitude, pente, ensoleillement, lat, lon, ph }, ou pour une
//         zone de 250 m { habitat, altitude, ensoleillement, lat, lon } (parts vaut alors null)
//   meteo : { lats, lons, champ(nom) → Float32Array } (sommes et moyennes déjà faites aux points)
//   jour : { annee, num, k } (k : rang du jour dans les champs)
export function evaluer(esp, cas, meteo, jour, c) {
  const zone = cas.habitat !== undefined;
  const habitat = zone ? cas.habitat
    : facteurHabitat(esp, cas.essence, cas.ouverte, cas.roche, cas.altitude, cas.pente, cas.lat, c, cas.ph ?? 0,
                     cas.relief ?? null);
  const parts = zone ? null
    : partsHabitat(esp, cas.essence, cas.ouverte, cas.roche, cas.altitude, cas.pente, cas.lat, c, cas.ph ?? 0,
                   cas.relief ?? null);
  const saison = facteurSaison(esp, jour, cas.lat, c);
  const it = interpolateur(meteo.lats, meteo.lons, cas.lat, cas.lon);
  const [jmin, jmax] = esp.pluie_jours;
  const pluie = pluieEfficace(it(meteo.champ(`pluie_${jmin}_${jmax}_${jour.k}`)), cas.ensoleillement, c);
  const episode = it(meteo.champ(`episode_${jmin}_${jmax}_${jour.k}`));
  const tSol = temperatureLocale(it(meteo.champ(`tsol_${jour.k}`)), cas.altitude, c.gradient_sol,
                                 cas.ensoleillement, c.soleil_sol);
  let gel = 0;
  for (let d = jour.k - 6; d <= jour.k; d++) {
    if (temperatureLocale(it(meteo.champ(`tmin_${d}`)), cas.altitude, c.gradient_air) < c.gel_seuil) gel++;
  }
  const f = facteursMeteo(esp, pluie, tSol, gel, episode, c);
  return { habitat, parts, saison, pluie, episode, tSol, gel, facteurs: f,
           indice: habitat * saison * f.pluie * f.episode * f.sol * f.gel };
}

// --- La saison typique (champi/saison_typique.py) -----------------------------------
// La météo moyenne d'un mois (saison × pluie × sol × gel, sur trois années passées), en table :
// T = { lat0, lon0, pas, ny, nx, altitudes, par } (carte.json, typique), v = les octets de
// data/typique/<code>_<mois>.png (une bande de ny lignes par altitude, latitudes croissantes).
// Bilinéaire en latitude et longitude, linéaire en altitude : saison_typique.Poids, même règle.
export function meteoTypique(v, T, lat, lon, altitude) {
  const fi = (lat - T.lat0) / T.pas, fj = (lon - T.lon0) / T.pas;
  const i0 = Math.min(Math.max(Math.floor(fi), 0), T.ny - 2);
  const j0 = Math.min(Math.max(Math.floor(fj), 0), T.nx - 2);
  const wi = Math.min(Math.max(fi - i0, 0), 1), wj = Math.min(Math.max(fj - j0, 0), 1);
  const A = T.altitudes, na = A.length;
  const fa = Math.min(Math.max((altitude - A[0]) / (A[1] - A[0]), 0), na - 1);
  const a0 = Math.min(Math.floor(fa), na - 2), wa = fa - a0;
  const plan = (a) => {
    const p = (a * T.ny + i0) * T.nx + j0, q = p + T.nx;
    return (v[p] * (1 - wi) + v[q] * wi) * (1 - wj) + (v[p + 1] * (1 - wi) + v[q + 1] * wi) * wj;
  };
  return (plan(a0) * (1 - wa) + plan(a0 + 1) * wa) / T.par;
}

// L'indice typique de chaque case (ou zone) d'un bloc : l'habitat × la météo moyenne du mois.
export function indicesTypiques(esp, cases, v, T, c) {
  const k = cases, n = k.lat.length;
  const sortie = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const h = k.habitat ? k.habitat[esp.code][i]
      : facteurHabitat(esp, k.essence[i], k.ouverte[i], k.roche[i], k.altitude[i], k.pente[i], k.lat[i], c,
                       k.ph ? k.ph[i] : 0, k.relief ? k.relief[i] : null);
    if (h === 0) continue;
    sortie[i] = h * meteoTypique(v, T, k.lat[i], k.lon[i], k.altitude[i]);
  }
  return sortie;
}
