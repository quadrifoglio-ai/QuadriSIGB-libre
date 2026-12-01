import { FormEvent, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ShieldCheck, ShieldOff, KeyRound } from 'lucide-react'
import { CodesSecours, DonneesEnrolement, EnrolementTotp, detail } from '../components/EnrolementTotp'
import { dateHeureFr } from '../lib/format'

interface Statut { actif: boolean; confirme_le: string | null; codes_secours_restants: number }

/** Sécurité du compte de l'agent : application d'authentification et codes de secours. */
export default function SecuriteCompte() {
  const qc = useQueryClient()
  const { data: statut } = useQuery<Statut>({
    queryKey: ['totp-statut'],
    queryFn: () => axios.get('/api/auth/mfa/totp/status').then(r => r.data),
  })
  const [enrolement, setEnrolement] = useState(false)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [geste, setGeste] = useState<null | 'retirer' | 'codes'>(null)
  const [mdp, setMdp] = useState('')
  const [erreur, setErreur] = useState('')

  const actualiser = () => qc.invalidateQueries({ queryKey: ['totp-statut'] })

  const envoyer = async (e: FormEvent) => {
    e.preventDefault()
    setErreur('')
    try {
      if (geste === 'retirer') {
        await axios.post('/api/auth/mfa/totp/disable', { password: mdp })
      } else {
        const r = await axios.post('/api/auth/mfa/totp/codes-secours', { password: mdp })
        setCodes(r.data.codes_secours)
      }
      setGeste(null)
      setMdp('')
      actualiser()
    } catch (err) {
      setErreur(detail(err, 'Opération refusée.'))
    }
  }

  return (
    <div className="p-6 max-w-xl">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><ShieldCheck size={20} className="text-primary" /> Sécurité du compte</h1>
      <p className="text-sm text-gray-500 mb-6">
        Une application d'authentification sur votre téléphone ajoute un code à votre mot de passe. Quelqu'un qui découvre votre mot de passe n'ouvre pas votre compte sans ce code.
      </p>

      <div className="bg-white rounded-2xl shadow-card p-6">
        {codes ? (
          <CodesSecours codes={codes} onFini={() => { setCodes(null); setEnrolement(false); actualiser() }} />
        ) : enrolement ? (
          <EnrolementTotp
            demarrer={() => axios.post<DonneesEnrolement>('/api/auth/mfa/totp/enroll').then(r => r.data)}
            confirmer={code => axios.post('/api/auth/mfa/totp/confirm', { code }).then(r => r.data.codes_secours)}
            onCodes={setCodes} />
        ) : statut?.actif ? (
          <div className="space-y-4">
            <p className="flex items-center gap-2 text-sm font-medium text-green-700"><ShieldCheck size={16} /> Application d'authentification active</p>
            {statut.confirme_le && <p className="text-sm text-gray-500">Activée le {dateHeureFr(statut.confirme_le)}.</p>}
            <p className="text-sm text-gray-500">Codes de secours restants : {statut.codes_secours_restants}.</p>
            {geste ? (
              <form onSubmit={envoyer} className="space-y-3 border-t border-gray-100 pt-4">
                <p className="text-sm text-gray-600">
                  {geste === 'retirer'
                    ? "Retirer l'application efface sa clé et vos codes de secours. Si votre rôle l'impose, vous en enrôlerez une nouvelle à la prochaine connexion."
                    : 'Un nouveau jeu de codes remplace le précédent, qui cesse de valoir.'}
                </p>
                <div>
                  <label htmlFor="mdp-securite" className="block text-sm font-medium text-gray-700 mb-1.5">Votre mot de passe</label>
                  <input id="mdp-securite" type="password" value={mdp} onChange={e => setMdp(e.target.value)} required autoFocus
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                </div>
                {erreur && <p role="alert" className="text-sm text-red-600">{erreur}</p>}
                <div className="flex gap-2">
                  <button type="button" onClick={() => { setGeste(null); setMdp(''); setErreur('') }} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
                  <button type="submit" className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">{geste === 'retirer' ? "Retirer l'application" : 'Remplacer les codes'}</button>
                </div>
              </form>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button onClick={() => setGeste('codes')} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-700 hover:bg-gray-50"><KeyRound size={14} /> Remplacer les codes de secours</button>
                <button onClick={() => setGeste('retirer')} className="flex items-center gap-1.5 px-3 py-2 border border-red-200 rounded-lg text-sm text-red-600 hover:bg-red-50"><ShieldOff size={14} /> Retirer l'application</button>
              </div>
            )}
          </div>
        ) : statut ? (
          <div className="space-y-4">
            <p className="flex items-center gap-2 text-sm text-gray-600"><ShieldOff size={16} className="text-gray-400" /> Aucune application d'authentification sur ce compte.</p>
            <button onClick={() => setEnrolement(true)} className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">Activer une application d'authentification</button>
          </div>
        ) : <p className="text-sm text-gray-400">Chargement…</p>}
      </div>
    </div>
  )
}
