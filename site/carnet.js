// Mon carnet : les trouvailles de l'utilisateur, gardées dans CE navigateur et nulle part ailleurs (le
// site n'a pas de serveur et rien n'en est envoyé). Un point, une date, une espèce, une note ; une
// sauvegarde par fichier. Ni groupe ni synchronisation.
import { liensItineraire } from "./itineraire.js";

const CLE = "champi-carnet";              // déclarée dans a-propos.html
const CLES_COINS = ["champi-coins", "champi-nom"];   // l'ancien carnet (retiré le 2026-11-27), relu une fois
const FORMAT = "champi-carnet";
const RAYON_M = 50;                       // deux trouvailles à moins de 50 m : le même repère sur la carte
const AUTRE = "autre";

const el = (tag, attrs = {}, ...enfants) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const e of enfants) n.append(e);
  return n;
};

const auJour = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Paris" });
const dateFr = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR",
  { day: "numeric", month: "long", year: "numeric" });

// Une trouvaille venue du navigateur ou d'un fichier : remise en forme, ou null si elle n'en a pas la
// forme. Une espèce que la carte ne connaît pas (ou plus) devient « autre » : rien ne se perd.
export function propre(t, codes) {
  if (!t || typeof t.id !== "string" || !t.id || !Number.isFinite(t.lat) || !Number.isFinite(t.lon)
      || Math.abs(t.lat) > 90 || Math.abs(t.lon) > 180 || !/^\d{4}-\d{2}-\d{2}$/.test(t.date)) return null;
  const o = { id: t.id.slice(0, 60), lat: Math.round(t.lat * 1e5) / 1e5, lon: Math.round(t.lon * 1e5) / 1e5,
              espece: codes.has(t.espece) ? t.espece : AUTRE, date: t.date };
  if (typeof t.note === "string" && t.note) o.note = t.note.slice(0, 200);
  if (typeof t.lieu === "string" && t.lieu) o.lieu = t.lieu.slice(0, 80);
  return o;
}

// Les trouvailles d'une sauvegarde (la sienne, ou un fichier de l'ancien « Mes coins ») ; null si ce
// n'en est pas une.
export function lireSauvegarde(texte, codes) {
  let doc;
  try { doc = JSON.parse(texte); } catch { return null; }
  const liste = doc?.format === FORMAT ? doc.trouvailles : doc?.format === "champi-coins" ? doc.coins : null;
  return Array.isArray(liste) ? liste.map((t) => propre(t, codes)).filter(Boolean) : null;
}

export function sauvegarde(trouvailles) {
  return JSON.stringify({ format: FORMAT, version: 1, exporte_le: auJour(), trouvailles }, null, 1);
}

// Ajoute sans doublon (par identifiant), les plus récentes d'abord.
export function fusionner(a, b) {
  const par = new Map([...a, ...b].map((t) => [t.id, t]));
  return [...par.values()].sort((x, y) => y.date.localeCompare(x.date) || x.id.localeCompare(y.id));
}

// Les coins notés avant le 2026-11-27 sur cet appareil : les siens seulement, pas ceux qu'on lui avait
// confiés ni ceux de son groupe.
export function anciens(coins, nom, codes) {
  if (!Array.isArray(coins)) return [];
  return coins.filter((c) => c && !c.de && (!c.auteur || c.auteur === nom)).map((c) => propre(c, codes))
    .filter(Boolean);
}

function metres(a, b) {
  return Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos(a.lat * Math.PI / 180));
}

export function regrouper(trouvailles) {
  const groupes = [];
  for (const t of trouvailles) {
    const g = groupes.find((x) => metres(x, t) <= RAYON_M);
    if (g) g.trouvailles.push(t);
    else groupes.push({ lat: t.lat, lon: t.lon, trouvailles: [t] });
  }
  return groupes;
}

function nouvelId() {
  return crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

/**
 * map : la carte Leaflet ; especes : règles par code ; ordre : codes dans l'ordre du site ;
 * especeChoisie() ; lieuEn(lat, lon) : Promise du nom de la commune (ou null) ; aller(lat, lon).
 * Rend { bouton(latlng) } : « Noter une trouvaille ici », pour la fenêtre d'une case.
 */
export function installerCarnet({ map, especes, ordre, especeChoisie, lieuEn, aller }) {
  const $ = (id) => document.getElementById(id);
  const codes = new Set(ordre);
  const nom = (code) => especes[code]?.nom ?? "Autre champignon";
  const message = (texte) => { $("carnet-message").textContent = texte; };

  let trouvailles = [];
  try {
    const garde = localStorage.getItem(CLE);
    if (garde !== null) {
      trouvailles = fusionner(JSON.parse(garde).map((t) => propre(t, codes)).filter(Boolean), []);
    } else {
      const [coins, prenom] = CLES_COINS.map((c) => localStorage.getItem(c));
      trouvailles = fusionner(anciens(JSON.parse(coins ?? "[]"), prenom ?? "", codes), []);
      if (trouvailles.length) localStorage.setItem(CLE, JSON.stringify(trouvailles));
    }
  } catch (err) { console.error(err); }

  function garder() {
    try {
      localStorage.setItem(CLE, JSON.stringify(trouvailles));
    } catch {
      message("Ce navigateur refuse de garder le carnet (navigation privée ?) : il sera perdu en fermant la page.");
    }
  }

  const calque = L.layerGroup().addTo(map);

  function effacer(t) {
    if (!confirm(`Effacer la trouvaille du ${dateFr(t.date)} ?`)) return;
    trouvailles = trouvailles.filter((x) => x.id !== t.id);
    garder();
    map.closePopup();
    dessiner();
  }

  const ligne = (t) => el("li", {},
    el("strong", {}, nom(t.espece)), ` · ${dateFr(t.date)}`, t.lieu ? ` · ${t.lieu}` : "",
    t.note ? el("div", { class: "muet" }, t.note) : "",
    el("div", { class: "carnet-gestes" },
      el("button", { type: "button", class: "lien", onclick: () => aller(t.lat, t.lon) }, "Voir sur la carte"),
      el("button", { type: "button", class: "lien", onclick: () => effacer(t) }, "Effacer")));

  function dessiner() {
    calque.clearLayers();
    for (const g of regrouper(trouvailles)) {
      const titre = nom(g.trouvailles[0].espece);
      const icone = L.divIcon({ className: "repere-carnet", iconSize: [24, 24],
        html: g.trouvailles.length > 1 ? String(g.trouvailles.length) : "" });
      L.marker([g.lat, g.lon], { icon: icone, title: titre, alt: `Mon carnet : ${titre}` })
        .bindPopup(() => el("div", { class: "carnet-bulle" },
          el("ul", {}, ...g.trouvailles.map(ligne)), liensItineraire(g.lat, g.lon)), { maxWidth: 280 })
        .addTo(calque);
    }
    const n = trouvailles.length;
    $("carnet-resume").textContent = n ? `${n} trouvaille${n > 1 ? "s" : ""}.` : "Rien de noté pour l'instant.";
    $("carnet-liste").replaceChildren(...trouvailles.map(ligne));
    $("carnet-sauver").hidden = !n;
  }

  // --- Noter ------------------------------------------------------------------------
  const dialogue = $("dialogue-carnet"), formulaire = $("carnet-form");
  const champ = (n) => formulaire.elements.namedItem(n);
  champ("espece").append(...ordre.map((c) => el("option", { value: c }, nom(c))),
    el("option", { value: AUTRE }, nom(AUTRE)));
  let point = null;

  function noter(latlng, precision = null) {
    point = latlng;
    formulaire.reset();
    champ("espece").value = especeChoisie();
    champ("date").value = champ("date").max = auJour();
    $("carnet-precision").textContent = precision
      ? `À la position du téléphone, à ${Math.round(precision)} m près.` : "Au point touché sur la carte.";
    dialogue.showModal();
  }

  $("carnet-annuler").addEventListener("click", () => dialogue.close());
  formulaire.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const { lat, lng } = point;
    const t = propre({ id: nouvelId(), lat, lon: lng, espece: champ("espece").value, date: champ("date").value,
                       note: champ("note").value.trim() }, codes);
    if (!t) return;
    dialogue.close();
    trouvailles = fusionner(trouvailles, [t]);
    garder();
    // Demande au navigateur de ne pas effacer ces données pour faire de la place.
    navigator.storage?.persist?.().catch(() => {});
    dessiner();
    message("Trouvaille notée.");
    const lieu = await lieuEn(t.lat, t.lon).catch(() => null);      // le nom de la commune, s'il est connu
    if (lieu && trouvailles.some((x) => x.id === t.id)) {
      trouvailles = trouvailles.map((x) => (x.id === t.id ? { ...x, lieu } : x));
      garder();
      dessiner();
    }
  });

  $("carnet-ici").addEventListener("click", () => {
    if (!navigator.geolocation) { message("Ce navigateur ne donne pas sa position."); return; }
    message("Recherche de la position…");
    navigator.geolocation.getCurrentPosition((pos) => {
      message("");
      const ll = L.latLng(pos.coords.latitude, pos.coords.longitude);
      map.setView(ll, Math.max(map.getZoom(), 14));
      noter(ll, pos.coords.accuracy);
    }, (err) => {
      message(err.code === err.PERMISSION_DENIED
        ? "Position refusée : autorisez-la dans le navigateur, ou touchez l'endroit sur la carte."
        : "Position introuvable pour l'instant. Réessayez à découvert, ou touchez l'endroit sur la carte.");
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 30000 });
  });

  // --- Sauvegarde -------------------------------------------------------------------
  $("carnet-sauver").addEventListener("click", async () => {
    const f = new File([sauvegarde(trouvailles)], `carnet-champignons-${auJour()}.json`, { type: "application/json" });
    // Sur téléphone, la feuille de partage (Fichiers, e-mail…) : un téléchargement s'y perd.
    if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [f] })) {
      try { await navigator.share({ files: [f], title: "Mon carnet de champignons" }); return; }
      catch (err) { if (err.name === "AbortError") return; }
    }
    const a = el("a", { href: URL.createObjectURL(f), download: f.name });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    message("Sauvegarde enregistrée. Gardez ce fichier ailleurs que sur ce téléphone.");
  });

  $("carnet-restaurer").addEventListener("click", () => $("carnet-fichier").click());
  $("carnet-fichier").addEventListener("change", async (ev) => {
    const f = ev.target.files[0];
    ev.target.value = "";
    if (!f) return;
    const lues = lireSauvegarde(await f.text(), codes);
    if (!lues) { message("Ce fichier n'est pas une sauvegarde du carnet."); return; }
    const avant = trouvailles.length;
    trouvailles = fusionner(trouvailles, lues);
    garder();
    dessiner();
    const n = trouvailles.length - avant;
    message(n ? `${n} trouvaille${n > 1 ? "s" : ""} ajoutée${n > 1 ? "s" : ""}.` : "Tout y était déjà.");
  });

  dessiner();
  return {
    bouton: (latlng) => el("button", { type: "button", class: "lien", onclick: () => noter(latlng) },
      "Noter une trouvaille ici"),
  };
}
