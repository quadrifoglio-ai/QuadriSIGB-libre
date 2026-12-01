import { useState, useEffect } from 'react'
import { Globe, Copy, Check, ExternalLink, ShieldAlert, Download } from 'lucide-react'
import axios from 'axios'

interface Agence { code: string; nb_notices: number; exclu: boolean }

export default function AdminSru() {
  const [copiedSru, setCopiedSru] = useState(false)
  const [copiedOai, setCopiedOai] = useState(false)
  const [agences, setAgences] = useState<Agence[]>([])
  const [exclues, setExclues] = useState<string[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    axios.get('/api/sru/agences').then(r => {
      setAgences(r.data.agences)
      setExclues(r.data.exclues)
    }).catch(() => {})
  }, [])

  const toggleAgence = (code: string) => {
    setExclues(prev => prev.includes(code) ? prev.filter(a => a !== code) : [...prev, code])
  }

  const saveAgences = async () => {
    setSaving(true)
    await axios.put('/api/sru/agences', { agences: exclues })
    setSaving(false)
  }
  const baseUrl = window.location.origin
  const sruUrl = `${baseUrl}/api/sru`
  const oaiUrl = `${baseUrl}/api/oai`

  const copyUrl = (url: string, setter: (v: boolean) => void) => {
    navigator.clipboard.writeText(url)
    setter(true)
    setTimeout(() => setter(false), 2000)
  }

  const sruExamples = [
    { label: 'Explain (capacités du serveur)', url: `${sruUrl}?operation=explain` },
    { label: 'Recherche par titre', url: `${sruUrl}?operation=searchRetrieve&query=dc.title%3D%22prince%22` },
    { label: 'Recherche par auteur', url: `${sruUrl}?operation=searchRetrieve&query=dc.creator%3D%22hugo%22` },
    { label: 'Recherche par ISBN', url: `${sruUrl}?operation=searchRetrieve&query=dc.identifier%3D%229782070408504%22` },
    { label: 'Recherche plein texte', url: `${sruUrl}?operation=searchRetrieve&query=montagne` },
    { label: 'Format UNIMARC XML', url: `${sruUrl}?operation=searchRetrieve&query=prince&recordSchema=unimarc&maximumRecords=5` },
  ]

  const oaiExamples = [
    { label: "Identify (informations sur l'entrepôt)", url: `${oaiUrl}?verb=Identify` },
    { label: 'Formats de métadonnées', url: `${oaiUrl}?verb=ListMetadataFormats` },
    { label: 'Liste des sets', url: `${oaiUrl}?verb=ListSets` },
    { label: 'Identifiants (Dublin Core)', url: `${oaiUrl}?verb=ListIdentifiers&metadataPrefix=oai_dc` },
    { label: 'Notices complètes (DC)', url: `${oaiUrl}?verb=ListRecords&metadataPrefix=oai_dc` },
    { label: 'Notices UNIMARC', url: `${oaiUrl}?verb=ListRecords&metadataPrefix=unimarc` },
    { label: 'Une notice par ID', url: `${oaiUrl}?verb=GetRecord&identifier=oai:quadrisigb:notice:1&metadataPrefix=oai_dc` },
  ]

  return (
    <div className="p-8 max-w-3xl">
      <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 mb-1">
        <Globe size={22} className="text-primary" /> Interopérabilité
      </h1>
      <p className="text-sm text-gray-500 mb-8">
        Protocoles d'exposition du catalogue aux systèmes externes : réseaux départementaux, portails, moissonneurs.
      </p>

      {/* ═══ SRU SECTION ═══ */}
      <h2 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
        <Globe size={18} className="text-primary" /> SRU 1.2 : Search/Retrieve via URL
      </h2>

      {/* URL du serveur SRU */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Point d'accès SRU</h3>
        <div className="flex items-center gap-2 bg-gray-50 rounded-lg p-3">
          <code className="flex-1 text-sm text-gray-800 font-mono break-all">{sruUrl}</code>
          <button onClick={() => copyUrl(sruUrl, setCopiedSru)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              copiedSru ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-200 text-gray-600 hover:bg-gray-300'}`}>
            {copiedSru ? <><Check size={12} /> Copié !</> : <><Copy size={12} /> Copier</>}
          </button>
        </div>
        <p className="text-xs text-gray-400 mt-2">
          Adresse publique, sans authentification : les portails, les réseaux départementaux et les autres systèmes de gestion peuvent y interroger le catalogue à la demande.
        </p>
      </div>

      {/* Capacités */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Index de recherche reconnus</h3>
        <div className="grid grid-cols-2 gap-2 text-sm">
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">dc.title</code> <span className="text-gray-400"> : Titre</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">dc.creator</code> <span className="text-gray-400"> : Auteur</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">dc.subject</code> <span className="text-gray-400"> : Sujet</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">dc.identifier</code> <span className="text-gray-400"> : ISBN</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">cql.anywhere</code> <span className="text-gray-400"> : Tous les champs</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><span className="text-gray-400">Mot simple = recherche plein texte</span></div>
        </div>
      </div>

      {/* Schemas */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Schémas de réponse</h3>
        <div className="space-y-2 text-sm">
          <div className="flex items-center gap-3 bg-gray-50 rounded-lg px-3 py-2">
            <code className="text-primary font-mono">dc</code>
            <span className="text-gray-600">Dublin Core (par défaut) : titre, auteur, date, ISBN, sujet, éditeur</span>
          </div>
          <div className="flex items-center gap-3 bg-gray-50 rounded-lg px-3 py-2">
            <code className="text-primary font-mono">unimarc</code>
            <span className="text-gray-600">UNIMARC XML (MarcXML) : zones MARC complètes</span>
          </div>
        </div>
      </div>

      {/* Exemples SRU */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-8">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Exemples de requêtes SRU</h3>
        <div className="space-y-2">
          {sruExamples.map((ex, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="text-sm text-gray-600 w-48 shrink-0">{ex.label}</span>
              <a href={ex.url} target="_blank" rel="noopener"
                className="text-xs text-primary hover:underline font-mono truncate flex items-center gap-1">
                <ExternalLink size={10} /> Tester
              </a>
            </div>
          ))}
        </div>
      </div>

      {/* ═══ OAI-PMH SECTION ═══ */}
      <h2 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
        <Download size={18} className="text-primary" /> OAI-PMH 2.0 : Moissonnage de métadonnées
      </h2>

      {/* URL du serveur OAI */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Point d'accès OAI-PMH</h3>
        <div className="flex items-center gap-2 bg-gray-50 rounded-lg p-3">
          <code className="flex-1 text-sm text-gray-800 font-mono break-all">{oaiUrl}</code>
          <button onClick={() => copyUrl(oaiUrl, setCopiedOai)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              copiedOai ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-200 text-gray-600 hover:bg-gray-300'}`}>
            {copiedOai ? <><Check size={12} /> Copié !</> : <><Copy size={12} /> Copier</>}
          </button>
        </div>
        <p className="text-xs text-gray-400 mt-2">
          Adresse publique, sans authentification : les moissonneurs, les portails et les réseaux départementaux peuvent y récolter le catalogue par date de modification.
        </p>
      </div>

      {/* Verbes OAI */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Opérations OAI-PMH reconnues</h3>
        <div className="space-y-2 text-sm">
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">Identify</code> <span className="text-gray-400"> : Informations sur l'entrepôt</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">ListMetadataFormats</code> <span className="text-gray-400"> : Formats de métadonnées disponibles</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">ListSets</code> <span className="text-gray-400"> : Groupements (sites, types de document)</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">ListIdentifiers</code> <span className="text-gray-400"> : En-têtes seuls (moissonnage léger)</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">ListRecords</code> <span className="text-gray-400"> : Notices complètes avec leurs métadonnées</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">GetRecord</code> <span className="text-gray-400"> : Une notice par identifiant</span></div>
        </div>
      </div>

      {/* Formats OAI */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Formats de métadonnées</h3>
        <div className="space-y-2 text-sm">
          <div className="flex items-center gap-3 bg-gray-50 rounded-lg px-3 py-2">
            <code className="text-primary font-mono">oai_dc</code>
            <span className="text-gray-600">Dublin Core simplifié : reconnu par tous les moissonneurs</span>
          </div>
          <div className="flex items-center gap-3 bg-gray-50 rounded-lg px-3 py-2">
            <code className="text-primary font-mono">unimarc</code>
            <span className="text-gray-600">UNIMARC XML (MarcXML) : zones MARC complètes</span>
          </div>
        </div>
      </div>

      {/* Sets OAI */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Ensembles disponibles</h3>
        <div className="space-y-2 text-sm">
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">site:1</code>, <code className="text-primary">site:2</code>... <span className="text-gray-400"> : Par site ou bibliothèque</span></div>
          <div className="bg-gray-50 rounded-lg px-3 py-2"><code className="text-primary">type:monographie</code>, <code className="text-primary">type:dvd</code>... <span className="text-gray-400"> : Par type de document</span></div>
        </div>
        <p className="text-xs text-gray-400 mt-2">
          Les paramètres <code>from</code> et <code>until</code> ouvrent le moissonnage par date de modification.
        </p>
      </div>

      {/* Exemples OAI */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 mb-8">
        <h3 className="text-sm font-semibold text-gray-700 mb-3">Exemples de requêtes OAI-PMH</h3>
        <div className="space-y-2">
          {oaiExamples.map((ex, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="text-sm text-gray-600 w-52 shrink-0">{ex.label}</span>
              <a href={ex.url} target="_blank" rel="noopener"
                className="text-xs text-primary hover:underline font-mono truncate flex items-center gap-1">
                <ExternalLink size={10} /> Tester
              </a>
            </div>
          ))}
        </div>
      </div>

      {/* ═══ AGENCES SECTION (shared) ═══ */}
      {agences.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-1 flex items-center gap-2">
            <ShieldAlert size={15} className="text-amber-500" /> Agences de catalogage (zone 801$b)
          </h2>
          <p className="text-xs text-gray-400 mb-3">
            Les notices cataloguées par une agence <strong>exclue</strong> ne sont exposées ni en SRU ni en OAI-PMH, au titre de la propriété intellectuelle.
          </p>
          <div className="space-y-1.5 max-h-64 overflow-y-auto">
            {agences.map(a => (
              <div key={a.code} className="flex items-center justify-between bg-gray-50 rounded-lg px-3 py-2">
                <div className="flex items-center gap-2">
                  <button onClick={() => toggleAgence(a.code)}
                    className={`relative w-9 h-5 rounded-full transition-colors ${exclues.includes(a.code) ? 'bg-red-400' : 'bg-emerald-400'}`}>
                    <span className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform ${exclues.includes(a.code) ? 'left-0.5' : 'left-4'}`} />
                  </button>
                  <span className="text-sm font-mono text-gray-700">{a.code}</span>
                  {exclues.includes(a.code) && <span className="text-xs text-red-500 font-medium">exclu</span>}
                </div>
                <span className="text-xs text-gray-400">{a.nb_notices} notice{a.nb_notices > 1 ? 's' : ''}</span>
              </div>
            ))}
          </div>
          <div className="flex justify-end mt-3">
            <button onClick={saveAgences} disabled={saving}
              className="px-4 py-2 text-sm font-medium text-white bg-primary rounded-lg hover:bg-primary/90 disabled:opacity-50">
              {saving ? 'Enregistrement...' : 'Enregistrer'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
