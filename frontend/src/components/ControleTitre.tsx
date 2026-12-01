import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { AlertTriangle, CheckCircle2 } from 'lucide-react'

interface Controle {
  catalogue: { notice_id: number; titre: string; auteur: string; nb_exemplaires: number; nb_disponibles: number }[]
  commandes: { commande_id: number; numero: string; titre: string; fournisseur_nom: string; quantite: number }[]
  suggestions: { id: number; titre: string; statut: string }[]
  doublon: boolean
}

/** Indique, pendant la saisie, si le titre existe déjà au catalogue, en commande ou en suggestion. */
export default function ControleTitre({ titre, auteur, isbn }: { titre: string; auteur?: string; isbn?: string }) {
  const [cle, setCle] = useState({ titre: '', auteur: '', isbn: '' })
  useEffect(() => {
    const t = setTimeout(() => setCle({ titre: titre.trim(), auteur: (auteur ?? '').trim(), isbn: (isbn ?? '').trim() }), 400)
    return () => clearTimeout(t)
  }, [titre, auteur, isbn])
  const pret = cle.titre.length >= 3 || cle.isbn.length >= 10
  const { data } = useQuery<Controle>({
    queryKey: ['acq-verifier', cle],
    queryFn: () => axios.get('/api/acquisitions/verifier', { params: cle }).then(r => r.data),
    enabled: pret,
  })
  if (!pret || !data) return null
  if (!data.doublon) {
    return <p role="status" className="text-xs text-green-700 flex items-center gap-1.5"><CheckCircle2 size={13} /> Aucun doublon au catalogue, en commande ni en suggestion.</p>
  }
  return (
    <div role="status" className="text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded-lg p-3 space-y-1">
      <p className="font-semibold flex items-center gap-1.5"><AlertTriangle size={13} /> Ce titre existe déjà</p>
      {data.catalogue.map(n => (
        <p key={n.notice_id}>Au catalogue : <Link to={`/notices/${n.notice_id}`} target="_blank" className="underline">{n.titre}</Link>, {n.nb_exemplaires} exemplaire(s) dont {n.nb_disponibles} disponible(s).</p>
      ))}
      {data.commandes.map(c => <p key={`${c.commande_id}-${c.titre}`}>En commande : {c.numero} chez {c.fournisseur_nom}, {c.quantite} exemplaire(s).</p>)}
      {data.suggestions.map(s => <p key={s.id}>En suggestion : {s.titre}.</p>)}
    </div>
  )
}
