import { useEffect, useRef, useState } from 'react'
import { listerWilayas, reglerChamp, restaurerChamp, supprimerChamp, wilayaDeVille } from '../api.js'
import { CONFIG_VIDE, groupesEffectifs } from '../champs.js'
import FenetreChamp from './FenetreChamp.jsx'

const SEUIL_CONFIANCE = 0.6

// Choix multiples ('B C') : liste des valeurs cochées
const morceaux = (texte) => String(texte ?? '').split(/[\s,;]+/).filter(Boolean)

// Pastille affichée à côté de chaque champ
function etatDuChamp(definition, extrait, modifie, manquant, modeEdition, wilaya = null) {
  if (definition.automatique) return { classe: 'auto', texte: 'Automatique' }
  if (manquant) return { classe: 'manquant', texte: 'Obligatoire' }
  // Wilaya : proposée d'après la ville (on le dit), ou à choisir quand la ville existe dans plusieurs wilayas
  if (wilaya && wilaya.valeur && wilaya.valeur === wilaya.deduite) return { classe: 'auto', texte: 'D’après la ville' }
  if (wilaya && !wilaya.valeur && wilaya.choix.length > 1) return { classe: 'verifier', texte: 'À choisir' }
  if (modifie) return { classe: 'modifie', texte: 'Corrigé' }
  if (modeEdition) return null
  if (definition.perso) return { classe: 'perso', texte: definition.facultatif ? 'Facultatif' : 'À saisir' }
  const lu = extrait && extrait.valeur
  if (definition.facultatif && !lu) return { classe: 'manuel', texte: 'Facultatif' }
  if (definition.manuel && !lu) return { classe: 'manuel', texte: 'À saisir' }
  if (!lu) return { classe: 'absent', texte: 'Non trouvé' }
  if (extrait.confiance >= SEUIL_CONFIANCE) return { classe: 'ok', texte: 'Lu' }
  return { classe: 'verifier', texte: 'À vérifier' }
}

/**
 * Affiche toutes les parties (groupes) du formulaire d'un document.
 * extraits : ce que l'OCR a lu (pastilles Lu / À vérifier...) ; modeEdition : modification d'un dossier.
 * config : réglages des champs (/api/formulaires). Si config.peut_gerer (administrateur ou employé autorisé),
 * chaque partie a ses boutons : Ajouter un champ, et pour chaque champ Modifier / Supprimer ;
 * onConfigChange() recharge les réglages après une modification.
 */
export default function ChampsDocument({ typeDocument, valeurs, onChange, extraits = {}, modifies = {},
                                         manquants = [], codeAutomatique = '', modeEdition = false,
                                         config = CONFIG_VIDE, conducteurs = [], onConfigChange = () => {} }) {
  const groupes = groupesEffectifs(typeDocument, config)
  const peutGerer = Boolean(config.peut_gerer)
  const [fenetre, setFenetre] = useState(null) // { mode, groupe?, definition? }
  const [erreurGestion, setErreurGestion] = useState(null)

  // ---- Wilaya remplie automatiquement d'après la ville (carte grise)
  const [listeWilayas, setListeWilayas] = useState([])
  const [wilayaVille, setWilayaVille] = useState(() => ({
    deduite: extraits.wilaya?.valeur || '', choix: extraits.wilaya?.choix_possibles || [],
  }))
  const avecWilaya = typeDocument === 'carte_grise'
  const ville = avecWilaya ? String(valeurs.ville ?? '') : null
  const villePrecedente = useRef(null)
  const valeursActuelles = useRef(valeurs)
  const changerActuel = useRef(onChange)
  useEffect(() => {
    valeursActuelles.current = valeurs
    changerActuel.current = onChange
  })

  useEffect(() => {
    if (avecWilaya) listerWilayas().then(setListeWilayas).catch(() => {})
  }, [avecWilaya])

  useEffect(() => {
    if (ville === null) return undefined
    const premiereFois = villePrecedente.current === null
    villePrecedente.current = ville
    // Résultat de l'analyse : la wilaya a déjà été déduite par le serveur
    if (premiereFois && extraits.wilaya) return undefined
    const minuterie = setTimeout(async () => {
      try {
        const trouve = ville.trim() ? await wilayaDeVille(ville) : { wilaya: '', choix: [] }
        setWilayaVille({ deduite: trouve.wilaya, choix: trouve.choix })
        const actuelle = valeursActuelles.current.wilaya || ''
        if (premiereFois) {
          // Dossier déjà enregistré : on ne remplace jamais une wilaya existante, on complète seulement
          if (!actuelle && trouve.wilaya) changerActuel.current('wilaya', trouve.wilaya)
        } else if (trouve.wilaya) {
          if (trouve.wilaya !== actuelle) changerActuel.current('wilaya', trouve.wilaya)
        } else if (trouve.choix.length > 1 && !trouve.choix.includes(actuelle)) {
          changerActuel.current('wilaya', '') // ville présente dans plusieurs wilayas : à choisir
        }
      } catch {
        // serveur injoignable : l'employé choisit la wilaya lui-même
      }
    }, premiereFois ? 0 : 400)
    return () => clearTimeout(minuterie)
  }, [ville, extraits.wilaya])

  async function gerer(appel) {
    setErreurGestion(null)
    try {
      await appel()
      onConfigChange()
    } catch (e) {
      setErreurGestion(e.message)
    }
  }

  function supprimer(definition) {
    const texte = definition.perso
      ? `Supprimer le champ « ${definition.libelle} » du formulaire ?\nLes valeurs déjà enregistrées sont conservées et le champ pourra être rétabli.`
      : `Retirer le champ « ${definition.libelle} » du formulaire ?\nIl ne sera plus affiché ni exigé ; les données déjà enregistrées sont conservées et le champ pourra être rétabli.`
    if (!window.confirm(texte)) return
    gerer(() => (definition.perso ? supprimerChamp(definition.id)
      : reglerChamp(typeDocument, definition.cle, { masque: true })))
  }

  function retablir(definition) {
    gerer(() => (definition.perso ? restaurerChamp(definition.id)
      : reglerChamp(typeDocument, definition.cle, { masque: false })))
  }

  function saisie(definition, manquant) {
    if (definition.automatique) {
      return <input id={`champ-${definition.cle}`} value={codeAutomatique} placeholder="Automatique" disabled />
    }
    const commun = {
      id: `champ-${definition.cle}`,
      value: valeurs[definition.cle] ?? '',
      onChange: (e) => onChange(definition.cle, e.target.value),
      'aria-invalid': manquant || undefined,
    }
    if (definition.conducteurs) {
      return (
        <select {...commun}>
          <option value="">— Aucun —</option>
          {conducteurs.map((c) => (
            <option key={c.id_conducteur} value={String(c.id_conducteur)}>
              {c.nom} {c.prenom || ''} · permis {c.num_permis}
            </option>
          ))}
        </select>
      )
    }
    const valeur = String(valeurs[definition.cle] ?? '')
    const choisir = (v) => onChange(definition.cle, v)
    if (definition.ouiNon) {
      // Deux cases : on coche la bonne réponse (aucune cochée = pas encore renseigné)
      return (
        <div className="cases-choix" role="group" aria-invalid={manquant || undefined}>
          {['Oui', 'Non'].map((option, i) => (
            <label key={option} className={`case-choix ${valeur === option ? 'cochee' : ''}`}>
              <input type="checkbox" id={i === 0 ? `champ-${definition.cle}` : undefined}
                     checked={valeur === option} onChange={(e) => choisir(e.target.checked ? option : '')} />
              {option}
            </label>
          ))}
        </div>
      )
    }
    if (definition.boutons) {
      // Choix limités affichés directement ; une valeur lue hors de la liste reste affichée (jamais perdue)
      const options = valeur && !definition.boutons.includes(valeur) ? [...definition.boutons, valeur] : definition.boutons
      return (
        <div className="choix-boutons" role="radiogroup" aria-invalid={manquant || undefined}>
          {options.map((option, i) => (
            <button key={option} type="button" role="radio" aria-checked={valeur === option}
                    id={i === 0 ? `champ-${definition.cle}` : undefined}
                    className={`choix-bouton ${valeur === option ? 'actif' : ''}`}
                    onClick={() => choisir(valeur === option ? '' : option)}>
              {option}
            </button>
          ))}
        </div>
      )
    }
    if (definition.multiple) {
      // Plusieurs choix (catégories du permis) : la valeur reste un texte 'B C', dans l'ordre de la liste ;
      // une catégorie lue qui n'est pas dans la liste est gardée
      const coches = morceaux(valeur)
      const options = [...definition.multiple, ...coches.filter((c) => !definition.multiple.includes(c))]
      const basculer = (option) => {
        const nouveaux = coches.includes(option) ? coches.filter((c) => c !== option) : [...coches, option]
        choisir(options.filter((o) => nouveaux.includes(o)).join(' '))
      }
      return (
        <div className="choix-boutons" role="group" aria-invalid={manquant || undefined}>
          {options.map((option, i) => (
            <button key={option} type="button" aria-pressed={coches.includes(option)}
                    id={i === 0 ? `champ-${definition.cle}` : undefined}
                    className={`choix-bouton ${coches.includes(option) ? 'actif' : ''}`}
                    onClick={() => basculer(option)}>
              {coches.includes(option) ? '✓ ' : ''}{option}
            </button>
          ))}
        </div>
      )
    }
    if (definition.wilaya) {
      const possibles = wilayaVille.choix.length > 1 ? wilayaVille.choix : []
      const autres = listeWilayas.filter((w) => !possibles.includes(w))
      return (
        <>
          <select {...commun}>
            <option value="">— Choisir la wilaya —</option>
            {valeur && !listeWilayas.includes(valeur) && <option value={valeur}>{valeur}</option>}
            {possibles.length > 0 && (
              <optgroup label="Wilayas possibles pour cette ville">
                {possibles.map((w) => <option key={w} value={w}>{w}</option>)}
              </optgroup>
            )}
            <optgroup label="Toutes les wilayas">
              {autres.map((w) => <option key={w} value={w}>{w}</option>)}
            </optgroup>
          </select>
          {possibles.length > 0 && !valeur && (
            <small className="champ-aide">Cette ville existe dans plusieurs wilayas : choisissez la bonne.</small>
          )}
        </>
      )
    }
    if (definition.choix) {
      return (
        <select {...commun}>
          <option value="">— Choisir —</option>
          {definition.choix.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      )
    }
    return (
      <>
        <input
          {...commun}
          type={definition.type || 'text'}
          dir={definition.arabe ? 'rtl' : 'auto'}
          lang={definition.arabe ? 'ar' : undefined}
          min={definition.type === 'number' && !definition.perso ? 0 : undefined}
          list={definition.suggestions ? `liste-${definition.cle}` : undefined}
          placeholder={definition.placeholder || (definition.manuel ? 'À saisir' : '')}
        />
        {definition.suggestions && (
          <datalist id={`liste-${definition.cle}`}>
            {definition.suggestions.map((s) => <option key={s} value={s} />)}
          </datalist>
        )}
      </>
    )
  }

  return (
    <>
      {erreurGestion && <div className="alerte erreur">{erreurGestion}</div>}
      {groupes.map((groupe) => (
    <section key={groupe.cle} className="carte groupe">
      <div className="groupe-entete">
        <h3>{groupe.titre}</h3>
        {peutGerer && (
          <button type="button" className="bouton petit bouton-ajout-champ"
                  onClick={() => setFenetre({ mode: 'ajout', groupe: groupe.cle })}>
            + Ajouter un champ
          </button>
        )}
      </div>
      <div className="grille">
        {groupe.champs.map((definition) => {
          const manquant = manquants.includes(definition.cle)
          const etat = etatDuChamp(definition, extraits[definition.cle], modifies[definition.cle], manquant, modeEdition,
            definition.wilaya ? { valeur: valeurs.wilaya || '', ...wilayaVille } : null)
          return (
            <div key={definition.cle}
                 className={`champ ${definition.large ? 'large' : ''} ${etat ? `etat-${etat.classe}` : ''}`}>
              <div className="champ-entete">
                {/* Champs à choix (cases, boutons) : l'étiquette n'est pas reliée, sinon un clic dessus choisirait la 1re option */}
                <label htmlFor={definition.ouiNon || definition.boutons || definition.multiple
                  ? undefined : `champ-${definition.cle}`}>
                  {definition.libelle}
                  {!definition.automatique && !definition.facultatif && <span className="obligatoire"> *</span>}
                </label>
                <span className="champ-badges">
                  {etat && <span className={`pastille ${etat.classe}`}>{etat.texte}</span>}
                  {peutGerer && !definition.automatique && (
                    <>
                      <button type="button" className="bouton-icone" title={`Modifier le champ « ${definition.libelle} »`}
                              aria-label={`Modifier le champ ${definition.libelle}`}
                              onClick={() => setFenetre({ mode: definition.perso ? 'ajoute' : 'origine', definition })}>
                        ✎
                      </button>
                      <button type="button" className="bouton-icone danger" title={`Supprimer le champ « ${definition.libelle} »`}
                              aria-label={`Supprimer le champ ${definition.libelle}`} onClick={() => supprimer(definition)}>
                        🗑
                      </button>
                    </>
                  )}
                </span>
              </div>
              {saisie(definition, manquant)}
              {/* Valeur lue en arabe puis convertie en caractères latins : on montre l'original pour comparer */}
              {extraits[definition.cle]?.original && (
                <small className="champ-original">
                  Sur le document : <span dir="rtl" lang="ar">{extraits[definition.cle].original}</span>
                </small>
              )}
              {definition.aide && <small className="champ-aide">{definition.aide}</small>}
            </div>
          )
        })}
      </div>
      {peutGerer && groupe.retires.length > 0 && (
        <div className="champs-retires">
          <span className="aide">Champs retirés de cette partie :</span>
          {groupe.retires.map((d) => (
            <button type="button" key={d.cle} className="bouton petit" onClick={() => retablir(d)}
                    title="Afficher de nouveau ce champ dans le formulaire">
              ↺ {d.libelle}
            </button>
          ))}
        </div>
      )}
    </section>
      ))}
      {fenetre && (
        <FenetreChamp
          {...fenetre}
          typeDocument={typeDocument}
          colonnesLibres={config.colonnes_libres}
          onFermer={() => setFenetre(null)}
          onEnregistre={() => { setFenetre(null); onConfigChange() }}
        />
      )}
    </>
  )
}
