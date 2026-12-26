// Pages Méthode et Face aux observations : tableaux construits depuis les JSON publiés,
// pour qu'un seuil changé dans champi/especes.py ne laisse jamais une page en retard.
// Chargé aussi par les pages générées chaque matin (champi/pages.py), qui se lisent sans lui.
import { evenement } from "./compteur.js";
import { partager } from "./partage.js";

const fr = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const fr2 = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });   // seuils de l'indice
const pct = (v) => `${Math.round(v * 100)} %`;
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
  "septembre", "octobre", "novembre", "décembre"];
const ROCHES = { 1: "calcaire", 2: "siliceuse", 3: "mixte ou argileuse" };

const el = (tag, attrs = {}, ...enfants) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const e of enfants) n.append(e);
  return n;
};

function dateCourte(mmjj) {
  const [m, j] = mmjj.split("-").map(Number);
  return `${j === 1 ? "1er" : j} ${MOIS[m - 1]}`;
}

function tableau(lignes) {
  const t = el("table");
  for (const [k, v] of lignes) t.append(el("tr", {}, el("th", { scope: "row" }, k), el("td", {}, v)));
  return el("div", { class: "tableau" }, t);
}

async function methode() {
  const [regles, carte] = await Promise.all([
    fetch("data/especes.json").then((r) => r.json()),
    fetch("data/carte.json").then((r) => r.json()),
  ]);
  const essences = carte.legendes.essences;
  const zone = document.getElementById("especes");
  zone.replaceChildren();
  for (const e of regles.especes) {
    const par = (min, max) => Object.entries(e.essences)
      .filter(([k, v]) => Number(k) > 0 && v >= min && v < max)
      .sort((a, b) => b[1] - a[1]).map(([k]) => essences[k].toLowerCase()).join(", ") || "—";
    const [s0, s1, s2, s3] = e.saison;
    const [a1, a2] = e.altitude;
    const [t0, t1, t2, t3] = e.sol;
    const [jmin, jmax] = e.pluie_jours;
    const [p0, p1] = e.pluie_mm;
    const roches = Object.entries(ROCHES).map(([k, n]) => `${n} ${fr.format(e.roches[k])}`).join(" · ");
    const lignes = [
      ["Saison", `pleine du ${dateCourte(s1)} au ${dateCourte(s2)}, possible du ${dateCourte(s0)} au ${dateCourte(s3)} (à ${fr.format(regles.communs.latitude_ref)}° N)`],
      ["Aspect", e.description],
      ["Milieu", e.habitat_texte],
      ["Forêts favorables", par(0.8, 2)],
      ["Forêts possibles", par(0.4, 0.8)],
      ["Roche (affinité)", roches],
      ...(e.sol_ph ? [["pH du sol", `plein de ${fr.format(e.ph[1])} à ${fr.format(e.ph[2])}, au plus bas ` +
        `${fr.format(e.ph_plancher)} sous ${fr.format(e.ph[0])} et au-dessus de ${fr.format(e.ph[3])} ; ` +
        "remplace la roche là où SoilGrids le connaît"]] : []),
      ["Altitude", `pleine jusqu'à ${fr.format(a1)} m, nulle au-dessus de ${fr.format(a2)} m (à ${fr.format(regles.communs.latitude_ref)}° N), ` +
        (e.plancher[1] > 0 ? `nulle sous ${fr.format(e.plancher[0])} m, pleine dès ${fr.format(e.plancher[1])} m (espèce de montagne)` : "pas de plancher")],
      ["Pluie", `cumul entre ${jmax} et ${jmin} jours avant : pleine pousse au-delà de ${fr.format(p1)} mm, rien sous ${fr.format(p0)} mm`],
      ["Grosse pluie", e.episode === false
        ? "non exigée : le sol du printemps sort de l'hiver déjà humide"
        : `la plus forte pluie de ${regles.communs.episode[0]} jours de suite dans cette fenêtre : pleine pousse au-delà de ${fr.format(regles.communs.episode[2])} mm, rien sous ${fr.format(regles.communs.episode[1])} mm`],
      ["Sol", `moyenne des 7 jours précédents : optimum de ${fr.format(t1)} à ${fr.format(t2)} °C, rien sous ${fr.format(t0)} °C ni au-dessus de ${fr.format(t3)} °C`],
      ["Gel", `chaque jour de gel de la semaine multiplie l'indice par ${fr.format(e.gel)}`],
      ["En pratique", e.meteo_texte],
    ];
    if (e.confusions) lignes.push(["Confusions possibles", e.confusions]);
    const carteEsp = el("details", { class: "regle" },
      el("summary", {}, el("strong", {}, e.nom), " ", el("span", { class: "latin" }, e.latin)), tableau(lignes));
    for (const l of e.limites) carteEsp.append(el("p", { class: "muet" }, `Limite : ${l}`));
    zone.append(carteEsp);
  }
  const c = regles.communs;
  document.getElementById("communs").replaceChildren(tableau([
    ["Température de l'air", `−${fr.format(c.gradient_air * 100)} °C par 100 m d'altitude`],
    ["Température du sol", `−${fr.format(c.gradient_sol * 100)} °C par 100 m ; jusqu'à +${fr.format(c.soleil_sol)} °C sur un versant sud très raide, autant en moins au nord`],
    ["Versant au soleil", `jusqu'à ${pct(c.secheresse_sud)} de la pluie « perdue » par évaporation sur un versant sud très raide`],
    ["Jour de gel", `température minimale de l'air sous ${fr.format(c.gel_seuil)} °C`],
    ["Forêt ouverte", `indice multiplié par ${fr.format(c.foret_ouverte)}`],
    ["Pente", `pleine jusqu'à ${fr.format(c.pente[0])}°, réduite jusqu'à ${pct(c.pente[2])} à ${fr.format(c.pente[1])}° et au-delà`],
    ["Latitude (loi de Hopkins)", `règles écrites à ${fr.format(c.latitude_ref)}° N ; par degré vers le sud, saison de printemps ${fr.format(c.hopkins_jours)} jours plus tôt, d'automne ${fr.format(c.hopkins_jours)} jours plus tard, plafond d'altitude ${fr.format(c.hopkins_metres)} m plus haut`],
    ["Classes de l'indice", carte.classes.slice(1).map((k, i) => `${k.nom.toLowerCase()} dès ${fr2.format(carte.classes[i].seuil)}`).join(" · ") +
      ` ; sous ${fr2.format(carte.classes[0].seuil)}, ${carte.classes[0].nom.toLowerCase()} (sans couleur). Seuils fixes : un jour sans pousse donne une carte pâle`],
    ["Verdict d'un département", `bonnes conditions quand ${pct(carte.niveaux.bon)} de ses forêts au moins ont un indice bon ou mieux, par endroits dès ${pct(carte.niveaux.endroits)}`],
    ...(carte.habituel ? [["Ce qui est habituel", `part des jours de la même décade où la météo de l'espèce (saison × pluie × sol × gel) atteint ${fr2.format(carte.habituel.seuil)}, de ${carte.habituel.periode[0]} à ${carte.habituel.periode[1]} (réanalyse ERA5), aux lieux d'observation de la vérification`]] : []),
  ]));
  document.getElementById("references").replaceChildren(...regles.references.map((r) => el("li", {}, r)));
}

function lecture(auc, ic) {
  if (ic[0] > 0.5) return "mieux que le hasard";
  if (ic[1] < 0.5) return "moins bien que le hasard";
  return "pas de différence nette avec le hasard";
}

function ecart(ic, mieux, pire) {
  if (ic[0] > 0) return mieux;
  if (ic[1] < 0) return pire;
  return "pas de différence nette";
}

const auc = (v, ic) => `${pct(v)} [${pct(ic[0])} – ${pct(ic[1])}]`;

async function validation() {
  const zone = document.getElementById("resultats");
  let v;
  try {
    v = await fetch("data/validation.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  } catch {
    zone.replaceChildren(el("p", {}, "Les résultats ne sont pas encore publiés."));
    return;
  }
  zone.replaceChildren(el("p", { class: "muet" },
    `Calculé le ${new Date(v.calcule_le).toLocaleDateString("fr-FR", { dateStyle: "long" })}, ` +
    `observations de ${v.periode[0]} à ${v.periode[1]}. Habitat : positions connues à ` +
    `${fr.format(v.incertitude_habitat_m / 1000)} km près ; météo : à ${fr.format(v.incertitude_meteo_m / 1000)} km près.`));
  for (const [code, r] of Object.entries(v.regions)) {
    const fond = el("p", { class: "muet" }, `Fond de comparaison : ${r.fond.toLocaleString("fr-FR")} sorties ` +
      "où d'autres champignons ont été observés dans cette zone.");
    const sections = Object.values(r.especes).map((e) => espece(e, v.min_cas, code === "france" ? "en France" : "dans cette zone"));
    if (code === "france") {
      zone.append(el("h2", {}, r.nom), fond, ...sections);
    } else {
      const testees = Object.values(r.especes).filter((e) => e.habitat.auc !== undefined || e.meteo.auc_mois !== undefined).length;
      zone.append(el("details", { class: "region" },
        el("summary", {}, el("strong", {}, r.nom), testees
          ? ` — ${testees} espèce${testees > 1 ? "s" : ""} sur ${Object.keys(r.especes).length} avec assez de cas`
          : " — trop peu d'observations pour conclure"),
        fond, ...sections));
    }
  }
}

// Les tests d'une espèce dans une zone.
function espece(e, minCas, ou) {
  const s = el("section", { class: "mesure" }, el("h3", {}, e.nom));
  const h = e.habitat;
  const m = e.meteo;
  const t = el("table", {}, el("tr", {}, el("th", {}, "Test"), el("th", { class: "num" }, "Cas"),
    el("th", {}, "Résultat"), el("th", {}, "Lecture")));
  const ligne = (test, n, res, lec) => t.append(el("tr", {}, el("td", {}, test),
    el("td", { class: "num" }, String(n)), el("td", {}, res), el("td", {}, lec)));
  if (h.auc !== undefined) {
    ligne("Habitat", h.n, auc(h.auc, h.ic), lecture(h.auc, h.ic));
    ligne("Forêt seule (référence)", h.n, auc(h.auc_foret, h.ic_foret),
      `habitat : ${ecart(h.ic_ecart, "mieux que la forêt seule", "moins bien que la forêt seule")}`);
    if (h.auc_ph !== undefined) {
      ligne("Habitat, pH du sol au lieu de la roche", h.n, `${pct(h.auc_ph)} (roche : ${pct(h.auc_roche)})`,
        `pH : ${ecart(h.ic_ecart_ph, "mieux que la roche", "moins bien que la roche")}`);
    }
  } else if (h.sans_carte) {
    ligne("Habitat", h.n, "—", "pas vérifié : une espèce des prés, sans carte fine");
  } else {
    ligne("Habitat", h.n, "—", `trop peu de cas (moins de ${minCas})`);
  }
  if (m.auc_mois !== undefined) {
    ligne("Météo, à mois égal", m.n, auc(m.auc_mois, m.ic_mois), lecture(m.auc_mois, m.ic_mois));
    ligne("Météo, sur la saison", m.n, auc(m.auc_saison, m.ic_saison), lecture(m.auc_saison, m.ic_saison));
    ligne("Calendrier seul (référence)", m.n, auc(m.auc_calendrier, m.ic_calendrier),
      `indice : ${ecart(m.ic_ecart, "mieux que le calendrier", "moins bien que le calendrier")}`);
  } else {
    ligne("Météo", m.n, "—", `trop peu de cas datés en saison (moins de ${minCas})`);
  }
  s.append(el("div", { class: "tableau" }, t));
  s.append(el("p", { class: "muet" }, `${e.observations.toLocaleString("fr-FR")} observations datées au jour ${ou}.` +
    (h.part_hors_foret !== undefined ? ` ${pct(h.part_hors_foret)} des cas d'habitat tombent hors forêt selon la BD Forêt.` : "") +
    (h.part_fond_pour_80 !== undefined ? ` Pour couvrir 80 % des cas, l'habitat retient ${pct(h.part_fond_pour_80)} des zones boisées.` : "")));
  return s;
}

if (document.getElementById("especes")) methode();
if (document.getElementById("resultats")) validation();
// Les espèces : filtrer la liste (toutes, en saison, forêt, prés).
function filtres(barre) {
  barre.hidden = false;
  const fiches = [...document.querySelectorAll(".especes-liste li")];
  for (const b of barre.querySelectorAll("button")) {
    b.addEventListener("click", () => {
      const f = b.dataset.filtre;
      for (const x of barre.querySelectorAll("button")) x.setAttribute("aria-pressed", String(x === b));
      for (const li of fiches) {
        li.hidden = !(f === "tout" || (f === "saison" ? li.dataset.saison === "oui" : li.dataset.milieu === f));
      }
    });
  }
}

// Les départements : la carte se repeint à l'espèce et au jour choisis, le classement aussi.
const NIVEAUX = ["hors saison", "conditions défavorables", "pousse possible, sans plus",
  "conditions favorables par endroits", "conditions favorables"];
function carteDepartements(choix) {
  const d = JSON.parse(document.getElementById("niveaux-deps").textContent);
  const liens = [...document.querySelectorAll(".carte-deps a[data-dep]")];
  let espece = d.defaut, jour = 0;
  // L'espèce regardée sur la carte, si elle en a une (clé déclarée dans a-propos.html).
  try {
    const vue = localStorage.getItem("champi-espece");
    if (vue && d.especes[vue]) espece = vue;
  } catch { /* rien de gardé */ }
  choix.hidden = false;
  const lien = (c) => el("a", { href: d.pages?.[c] ?? `${c}.html` }, d.noms[c] ?? c);
  function peindre() {
    const x = d.especes[espece];
    const niveaux = x.niveaux[jour];
    liens.forEach((a, i) => {
      const n = niveaux[i];
      a.querySelector("path").setAttribute("class", `n${n}`);
      a.querySelector("title").textContent = `${d.noms[a.dataset.dep]} : ${n === "x" ? "rien de calculé" : x.mots?.[n] ?? NIVEAUX[n]}`;
    });
    const juges = [...niveaux].filter((n) => n !== "x");
    liens[0]?.closest("svg").classList.toggle("calme", juges.includes("0") && juges.includes("1") &&
      juges.filter((n) => n > "1").length < juges.length * 0.05);
    document.getElementById("titre-carte-deps").textContent = `${x.nom}, ${d.jours[jour]}`;
    const [bons, endroits] = x.tete[jour];
    const zone = document.getElementById("classement-deps");
    zone.replaceChildren();
    for (const [codes, quoi] of [[bons, "Conditions favorables"], [endroits, x.mots ? "C'est la période" : "Par endroits"]]) {
      if (!codes.length) continue;
      const p = el("p", {}, el("strong", {}, quoi), ` (${codes.length}) : `);
      codes.forEach((c, k) => p.append(k ? ", " : "", lien(c)));
      p.append(".");
      zone.append(p);
    }
    if (!bons.length && !endroits.length) zone.append(el("p", {}, "Aucun département aux bonnes conditions ce jour-là."));
    for (const b of choix.querySelectorAll("[data-espece]")) b.setAttribute("aria-pressed", String(b.dataset.espece === espece));
    for (const b of choix.querySelectorAll("[data-jour]")) b.setAttribute("aria-pressed", String(Number(b.dataset.jour) === jour));
    // Sur téléphone, chaque rangée défile : le choix fait y reste visible.
    for (const b of choix.querySelectorAll('[aria-pressed="true"]')) {
      const rang = b.parentElement;
      rang.scrollTo({ left: b.offsetLeft - rang.offsetLeft - (rang.clientWidth - b.offsetWidth) / 2 });
    }
  }
  for (const b of choix.querySelectorAll("[data-espece]")) b.addEventListener("click", () => { espece = b.dataset.espece; peindre(); });
  for (const b of choix.querySelectorAll("[data-jour]")) b.addEventListener("click", () => { jour = Number(b.dataset.jour); peindre(); });
  if (espece !== d.defaut) peindre();
}

// Accueil : la carte de la une change d'espèce (ou toutes), avec ses contours, sa légende et
// les liens vers la carte ; l'espèce regardée sur la carte d'abord, si elle est proposée.
function uneCarte(groupe) {
  const d = JSON.parse(document.getElementById("une-donnees").textContent);
  const figure = groupe.closest(".une-carte");
  const img = figure.querySelector(".une-fond img");
  const fond = figure.querySelector(".une-fond");
  const legende = figure.querySelector("figcaption");
  const contours = [...figure.querySelectorAll("svg a[data-dep]")];
  const liens = [...document.querySelectorAll("a[data-une-lien]")].map((a) => [a, a.getAttribute("href")]);
  const boutons = [...groupe.querySelectorAll("[data-une]")];
  let choix = d.defaut;
  try {
    const vue = localStorage.getItem("champi-espece");
    if (vue && d.vues[vue]) choix = vue;
  } catch { /* rien de gardé */ }
  // Les choix passent derrière un « # » (pages.lien_carte) : une seule adresse pour les moteurs.
  const avec = (base, espece) => espece ? `${base}${base.includes("#") ? "&" : "#"}espece=${espece}` : base;
  function montrer() {
    const v = d.vues[choix];
    img.src = v.image;
    img.alt = v.alt;
    legende.textContent = v.legende;
    fond.href = avec("carte/", v.espece);
    for (const [a, base] of liens) a.href = avec(base, v.espece);
    contours.forEach((a, i) => {
      const n = v.niveaux[i];
      a.setAttribute("href", avec(`carte/#departement=${a.dataset.dep}`, v.espece));
      a.querySelector("title").textContent = `${d.noms[a.dataset.dep]} : ${n === "x" ? "rien de calculé" : NIVEAUX[n]}`;
    });
    for (const b of boutons) b.setAttribute("aria-pressed", String(b.dataset.une === choix));
  }
  for (const b of boutons) {
    // L'image se charge dès le survol : elle est prête au clic.
    const charger = () => { new Image().src = d.vues[b.dataset.une].image; };
    b.addEventListener("pointerenter", charger, { once: true });
    b.addEventListener("focus", charger, { once: true });
    b.addEventListener("click", () => { choix = b.dataset.une; montrer(); });
  }
  groupe.hidden = false;
  montrer();
}

// Une page calculée pour un jour passé : la mise à jour de la nuit n'a pas eu lieu (GitHub lance
// parfois son départ programmé avec des heures de retard). Le dire en tête, comme la carte.
function perime(p) {
  const jour = p.dataset.premierJour;
  if (jour >= new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Paris" })) return;
  const [a, m, j] = jour.split("-").map(Number);
  const nom = new Date(Date.UTC(a, m - 1, j)).toLocaleDateString("fr-FR", { weekday: "long", timeZone: "UTC" });
  document.querySelector(".page").prepend(el("p", { class: "alerte perime" },
    `Cette page date du ${nom} ${j === 1 ? "1er" : j} ${MOIS[m - 1]} : la mise à jour de cette nuit n'a pas `
    + "encore eu lieu, et « aujourd'hui » y désigne ce jour-là."));
}

// « Vous êtes allé aux champignons ? » (audit du 2026-12-20) : un clic anonyme, un événement du
// compteur (sortie-panier-85, sortie-bredouille-85), rien de gardé. Caché sans JavaScript.
function sortie(bloc) {
  const dep = bloc.dataset.sortie;
  bloc.hidden = false;
  for (const b of bloc.querySelectorAll("[data-reponse]")) {
    b.addEventListener("click", () => {
      evenement(`sortie-${b.dataset.reponse}-${dep}`);
      bloc.replaceChildren(el("p", { class: "muet" },
        b.dataset.reponse === "panier" ? "Merci ! Faites contrôler la récolte avant de la cuisiner." : "Merci, c'est noté."));
    }, { once: true });
  }
}

// La lettre de la pousse (audit du 2026-12-20) : le formulaire poste au service d'envoi (Brevo) ; ici,
// sans quitter la page, puis « vérifiez vos e-mails ». Sans réponse lisible, l'envoi classique prend le
// relais (la page du service). Le département de la carte d'abord, s'il est gardé.
// Plusieurs départements : la liste ajoute (un département, ou toute une région), les choix s'affichent en
// étiquettes qu'on retire, et le champ envoyé les joint par des virgules (« 22,29,35 »).
const LETTRE_MAX = 15;
function plusieursDepartements(f, choix) {
  const noms = new Map([...choix.options].filter((o) => o.value && !o.value.includes(",")).map((o) => [o.value, o.textContent]));
  const choisis = new Set();
  const champ = el("input", { type: "hidden", name: "DEPARTEMENT" });
  choix.removeAttribute("name");
  choix.required = false;
  const liste = el("ul", { class: "lettre-choisis", "aria-live": "polite" });
  choix.closest("label").after(liste);
  f.append(champ);
  const dessiner = () => {
    liste.replaceChildren(...[...choisis].map((c) => {
      const retirer = el("button", { type: "button", "aria-label": `Retirer ${noms.get(c)}` }, "×");
      retirer.addEventListener("click", () => { choisis.delete(c); dessiner(); });
      return el("li", {}, noms.get(c), retirer);
    }));
    champ.value = [...choisis].join(",");
    choix.options[0].textContent = choisis.size ? "Ajouter un département ou une région…" : "Choisir un département ou une région…";
    choix.setCustomValidity("");
  };
  const ajouter = (valeur) => {
    for (const c of valeur.split(",")) if (noms.has(c) && choisis.size < LETTRE_MAX) choisis.add(c);
    dessiner();
  };
  choix.addEventListener("change", () => { ajouter(choix.value); choix.value = ""; });
  try {
    const c = localStorage.getItem("champi-departement");
    if (c) ajouter(c);
  } catch { /* rien de gardé */ }
  return () => {
    if (choisis.size) return true;
    choix.setCustomValidity("Choisissez au moins un département.");
    choix.reportValidity();
    return false;
  };
}

// Les alertes : les espèces ne se montrent qu'une fois un seuil choisi ; « 4:cepe,girolle » part dans ALERTE.
function alertes(f) {
  const seuil = f.querySelector("[data-lettre-alerte]");
  const especes = f.querySelector(".lettre-especes");
  const champ = el("input", { type: "hidden", name: "ALERTE" });
  seuil.removeAttribute("name");
  f.append(champ);
  const montrer = () => { especes.hidden = !seuil.value; };
  seuil.addEventListener("change", montrer);
  montrer();
  return () => {
    const codes = [...especes.querySelectorAll("input:checked")].map((c) => c.value);
    champ.value = seuil.value && codes.length ? `${seuil.value}:${codes.join(",")}` : seuil.value;
  };
}
function lettre(f) {
  const choix = f.querySelector("[data-lettre-departement]");
  const valide = choix ? plusieursDepartements(f, choix) : () => true;
  const composer = f.querySelector("[data-lettre-alerte]") ? alertes(f) : () => {};
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!valide()) return;
    composer();
    const bouton = f.querySelector('button[type="submit"]');
    bouton.disabled = true;
    try {
      const r = await fetch(f.action, { method: "POST", body: new FormData(f), headers: { Accept: "application/json" } });
      const j = await r.json();
      if (!r.ok || j.success === false) throw new Error("refus");
      evenement("lettre-inscription");
      f.replaceChildren(el("h2", {}, "Plus qu'une étape"),
        el("p", {}, "Un e-mail de confirmation vient de partir : cliquez sur son lien pour recevoir la lettre."),
        el("p", { class: "muet" }, "Rien reçu ? Regardez dans les indésirables."));
    } catch {
      bouton.disabled = false;
      HTMLFormElement.prototype.submit.call(f);
    }
  });
}

const datee = document.querySelector("[data-premier-jour]");
if (datee) perime(datee);
for (const b of document.querySelectorAll("[data-filtres]")) filtres(b);
for (const c of document.querySelectorAll("[data-carte-deps]")) carteDepartements(c);
// « Mon département » : la liste mène à sa page ; le dernier département choisi sur la carte y est déjà.
function allerDepartement(p) {
  const s = p.querySelector("select");
  try {
    const memo = localStorage.getItem("champi-departement");
    const o = memo && s.querySelector(`option[data-dep="${CSS.escape(memo)}"]`);
    if (o) p.append(" · ", el("a", { href: o.value }, `Ma page : ${o.textContent.split(" – ")[1]}`));
  } catch { /* rien de gardé */ }
  s.addEventListener("change", () => { if (s.value) location.href = s.value; });
  p.hidden = false;
}
for (const p of document.querySelectorAll("[data-aller-dep]")) allerDepartement(p);
for (const g of document.querySelectorAll("[data-une-especes]")) uneCarte(g);
for (const b of document.querySelectorAll("[data-sortie]")) sortie(b);
for (const f of document.querySelectorAll("form.lettre")) lettre(f);
// Le bouton Partager des pages générées : caché tant que ce script n'a pas tourné.
for (const b of document.querySelectorAll("[data-partager]")) {
  b.hidden = false;
  b.addEventListener("click", () => partager({ titre: document.title, texte: "La champimétéo du jour : où chercher des champignons", url: location.href.split("#")[0] }, b));
}
