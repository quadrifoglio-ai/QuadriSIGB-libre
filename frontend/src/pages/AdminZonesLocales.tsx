import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Tag, Check, X } from 'lucide-react'
import { demander } from '../lib/dialogue'

interface Valeur { id: number; valeur: string; ordre: number; actif: number }
interface Zone { numero: 1 | 2 | 3; libelle: string; aide: string; actif: boolean; valeurs: Valeur[] }
interface Usage { valeur: string; nb: number }

export default function AdminZonesLocales() {
  const qc = useQueryClient()
  const [erreur, setErreur] = useState('')

  const { data: zones = [] } = useQuery<Zone[]>({
    queryKey: ['zones-locales-admin'],
    queryFn: () => axios.get('/api/zones-locales-exemplaire?actives_seulement=false').then(r => r.data),
  })

  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['zones-locales-admin'] })
    qc.invalidateQueries({ queryKey: ['zones-locales-exemplaire'] })
  }

  return (
    <div className="p-8 max-w-4xl">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Tag size={22} className="text-primary" />
          Zones locales de l'exemplaire
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Trois champs que vous nommez vous-même et dont vous fixez les valeurs autorisées.
          Une zone activée apparaît dans l'onglet Gestion de la fiche d'exemplaire, dans les
          filtres de la recherche professionnelle et dans le choix des colonnes d'export.
        </p>
      </div>

      {erreur && (
        <div className="mb-4 flex items-center gap-3 bg-red-50 border border-red-200 text-red-600 px-4 py-3 rounded-xl text-sm">
          <span>{erreur}</span>
          <button onClick={() => setErreur('')} className="ml-auto"><X size={14} /></button>
        </div>
      )}

      <div className="space-y-5">
        {zones.map(zone => (
          <FicheZone key={zone.numero} zone={zone} onChange={rafraichir} onErreur={setErreur} />
        ))}
      </div>
    </div>
  )
}

function FicheZone({ zone, onChange, onErreur }: {
  zone: Zone; onChange: () => void; onErreur: (m: string) => void
}) {
  const uid = useId()
  const [libelle, setLibelle] = useState(zone.libelle)
  const [aide, setAide] = useState(zone.aide)
  const [nouvelleValeur, setNouvelleValeur] = useState('')

  const { data: usage = [] } = useQuery<Usage[]>({
    queryKey: ['zone-locale-usage', zone.numero],
    queryFn: () => axios.get(`/api/zones-locales-exemplaire/${zone.numero}/usage`).then(r => r.data),
  })
  const employes = usage.reduce((total, u) => total + u.nb, 0)
  const parValeur = new Map(usage.map(u => [u.valeur, u.nb]))

  const echec = (e: any) => onErreur(e.response?.data?.detail ?? 'Enregistrement refusé')

  const zoneMut = useMutation({
    mutationFn: (corps: { libelle: string; aide: string; actif: boolean }) =>
      axios.put(`/api/zones-locales-exemplaire/${zone.numero}`, corps),
    onSuccess: () => { onErreur(''); onChange() },
    onError: echec,
  })

  const ajoutMut = useMutation({
    mutationFn: (valeur: string) =>
      axios.post(`/api/zones-locales-exemplaire/${zone.numero}/valeurs`,
        { valeur, ordre: zone.valeurs.length + 1, actif: true }),
    onSuccess: () => { setNouvelleValeur(''); onErreur(''); onChange() },
    onError: echec,
  })

  const bascule = useMutation({
    mutationFn: (v: Valeur) =>
      axios.put(`/api/zones-locales-exemplaire/valeurs/${v.id}`,
        { valeur: v.valeur, ordre: v.ordre, actif: !v.actif }),
    onSuccess: () => { onErreur(''); onChange() },
    onError: echec,
  })

  const suppressionMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/zones-locales-exemplaire/valeurs/${id}`),
    onSuccess: () => { onErreur(''); onChange() },
    onError: echec,
  })

  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-5">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div className="flex-1 grid grid-cols-2 gap-3">
          <div>
            <label htmlFor={`${uid}-libelle`} className="block text-xs text-gray-500 mb-1">
              Nom de la zone {zone.numero} <span className="text-red-400">*</span>
            </label>
            <input id={`${uid}-libelle`} value={libelle} onChange={e => setLibelle(e.target.value)}
              placeholder="ex: Programme d'enseignement"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-aide`} className="block text-xs text-gray-500 mb-1">Aide de saisie</label>
            <input id={`${uid}-aide`} value={aide} onChange={e => setAide(e.target.value)}
              placeholder="Phrase affichée sous le champ dans la fiche"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
          </div>
        </div>
        <div className="pt-6 flex items-center gap-2 shrink-0">
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={zone.actif}
              onChange={e => zoneMut.mutate({ libelle, aide, actif: e.target.checked })}
              className="rounded" />
            <span className="text-gray-700">Ouverte</span>
          </label>
          <button onClick={() => zoneMut.mutate({ libelle, aide, actif: zone.actif })}
            disabled={zoneMut.isPending}
            className="bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
            Enregistrer
          </button>
        </div>
      </div>

      <p className="text-xs text-gray-400 mb-3">
        {zone.actif
          ? `Zone ouverte : ${employes} exemplaire(s) la renseignent.`
          : "Zone fermée : elle n'apparaît ni dans la fiche, ni en recherche, ni dans les exports. Les valeurs déjà saisies sont conservées."}
      </p>

      <div className="flex flex-wrap gap-2 mb-3">
        {zone.valeurs.length === 0 && (
          <span className="text-xs text-gray-300">Aucune valeur autorisée : les agents ne pourront rien saisir.</span>
        )}
        {zone.valeurs.map(v => (
          <span key={v.id}
            className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border ${
              v.actif ? 'bg-primary/5 text-primary border-primary/20' : 'bg-gray-50 text-gray-400 border-gray-200'}`}>
            {v.valeur}
            {(parValeur.get(v.valeur) ?? 0) > 0 && (
              <span className="text-[10px] opacity-60">{parValeur.get(v.valeur)}</span>
            )}
            <button onClick={() => bascule.mutate(v)} title={v.actif ? 'Retirer du choix' : 'Remettre au choix'}
              className="hover:text-gray-700">
              {v.actif ? <X size={11} /> : <Check size={11} />}
            </button>
            <button onClick={async () => { if (await demander(`Supprimer « ${v.valeur} » ?`)) suppressionMut.mutate(v.id) }}
              title="Supprimer définitivement" className="hover:text-red-500">
              <Trash2 size={11} />
            </button>
          </span>
        ))}
      </div>

      <div className="flex gap-2">
        <input value={nouvelleValeur} onChange={e => setNouvelleValeur(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && nouvelleValeur.trim()) ajoutMut.mutate(nouvelleValeur.trim()) }}
          placeholder="Ajouter une valeur autorisée"
          className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        <button onClick={() => { if (nouvelleValeur.trim()) ajoutMut.mutate(nouvelleValeur.trim()) }}
          disabled={!nouvelleValeur.trim() || ajoutMut.isPending}
          className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-4 py-2 rounded-lg text-sm font-medium hover:bg-gray-50 disabled:opacity-40">
          <Plus size={14} /> Ajouter
        </button>
      </div>
    </div>
  )
}
