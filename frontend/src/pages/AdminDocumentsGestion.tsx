import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Download, FileText } from 'lucide-react'
import { notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { Modeles } from './AdminAcquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const FORMATS = [['pdf', 'PDF'], ['docx', 'Word (.docx)'], ['odt', 'OpenDocument (.odt)']]

function enregistrer(blob: Blob, nom: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = nom; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}

/** Éditions du réseau, tirées de la base au format choisi. */
function Editions() {
  const uid = useId()
  const [format, setFormat] = useState('docx')
  const [evenement, setEvenement] = useState('')
  const { data: evenements = [] } = useQuery<any[]>({
    queryKey: ['documents-evenements'],
    queryFn: () => axios.get('/api/action-culturelle/evenements').then(r => r.data).catch(() => []),
  })
  async function tirer(chemin: string, nom: string) {
    try {
      const r = await axios.get(`/api/documents-gestion/${chemin}`, { params: { format }, responseType: 'blob' })
      enregistrer(r.data, `${nom}.${format}`)
      notifier('Document produit.', 'succes')
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <section className="bg-white rounded-xl shadow-card p-5 max-w-3xl space-y-3" data-testid="editions">
      <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><FileText size={15} /> Éditions</h2>
      <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Format</label>
        <select id={`${uid}-f`} value={format} onChange={e => setFormat(e.target.value)} className={inputCls}>
          {FORMATS.map(([c, l]) => <option key={c} value={c}>{l}</option>)}
        </select></div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => tirer('nouveautes', 'nouveautes')} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm"><Download size={14} /> Liste de nouveautés</button>
        <button type="button" onClick={() => tirer('fermetures', 'fermetures')} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm"><Download size={14} /> Fermetures à venir</button>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div><label htmlFor={`${uid}-e`} className="text-xs text-gray-500 block mb-1">Animation</label>
          <select id={`${uid}-e`} value={evenement} onChange={e => setEvenement(e.target.value)} className={inputCls}>
            <option value="">Choisir une animation</option>
            {evenements.map(e => <option key={e.id} value={e.id}>{e.titre}</option>)}
          </select></div>
        <button type="button" disabled={!evenement} onClick={() => tirer(`invitations/${evenement}`, 'invitation')} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40"><Download size={14} /> Invitation</button>
      </div>
      <p className="text-xs text-gray-500">Word, LibreOffice Writer et OnlyOffice peuvent ouvrir ces fichiers. La bibliographie se tire depuis un panier de notices, les statistiques depuis le constructeur de statistiques, les lettres depuis l'écran des courriers à imprimer.</p>
    </section>
  )
}

/** Mise en forme de chaque document de gestion : police, taille, couleur, en-tête, pied et logo. */
export default function AdminDocumentsGestion() {
  const { data: types = [] } = useQuery<{ code: string; libelle: string }[]>({
    queryKey: ['documents-types'], queryFn: () => axios.get('/api/documents-gestion/types').then(r => r.data),
  })
  return (
    <div className="p-6 space-y-5">
      <h1 className="text-xl font-bold text-gray-900">Documents de gestion</h1>
      {types.length > 0 && <Modeles types={types} />}
      <Editions />
    </div>
  )
}
