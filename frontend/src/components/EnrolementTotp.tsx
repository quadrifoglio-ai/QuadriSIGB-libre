import { FormEvent, useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { AlertCircle, Check, Copy, Smartphone } from 'lucide-react'

export interface DonneesEnrolement {
  secret: string
  otpauth_uri: string
  qr_data_uri: string | null
}

/** Les codes de secours ne s'affichent qu'une fois : l'agent les conserve, puis il confirme. */
export function CodesSecours({ codes, onFini }: { codes: string[]; onFini: () => void }) {
  const [conserve, setConserve] = useState(false)
  const [copie, setCopie] = useState(false)
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Conservez ces dix codes en lieu sûr, hors de votre téléphone. Chacun ouvre une seule connexion si vous perdez votre appareil. Ils ne s'afficheront plus.
      </p>
      <ul className="grid grid-cols-2 gap-2 bg-gray-50 border border-gray-200 rounded-lg p-3 font-mono text-sm text-gray-800" aria-label="Codes de secours">
        {codes.map(c => <li key={c} className="text-center">{c}</li>)}
      </ul>
      <button type="button" onClick={() => { navigator.clipboard?.writeText(codes.join('\n')); setCopie(true) }}
        className="flex items-center gap-1.5 text-xs text-primary hover:underline">
        {copie ? <Check size={13} /> : <Copy size={13} />} {copie ? 'Codes copiés' : 'Copier les codes'}
      </button>
      <label className="flex items-center gap-2 text-sm text-gray-700">
        <input type="checkbox" checked={conserve} onChange={e => setConserve(e.target.checked)} />
        J'ai conservé mes codes de secours
      </label>
      <button type="button" disabled={!conserve} onClick={onFini}
        className="w-full bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
        Terminer
      </button>
    </div>
  )
}

/**
 * Enrôlement d'une application d'authentification : image à photographier, clé à recopier, premier code.
 * Sert à l'écran de connexion comme à l'écran « Sécurité du compte » : seuls les deux appels diffèrent.
 */
export function EnrolementTotp({ demarrer, confirmer, onCodes }: {
  demarrer: () => Promise<DonneesEnrolement>
  confirmer: (code: string) => Promise<string[]>
  onCodes: (codes: string[]) => void
}) {
  const [donnees, setDonnees] = useState<DonneesEnrolement | null>(null)
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)

  // Un second appel tirerait une autre clé que celle affichée : l'enrôlement démarre une seule fois.
  const demarre = useRef(false)
  useEffect(() => {
    if (demarre.current) return
    demarre.current = true
    demarrer().then(setDonnees).catch(e => setErreur(detail(e, "L'enrôlement n'a pas pu démarrer.")))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const envoyer = async (e: FormEvent) => {
    e.preventDefault()
    setErreur('')
    setOccupe(true)
    try {
      onCodes(await confirmer(code.trim()))
    } catch (err) {
      setErreur(detail(err, 'Code refusé.'))
      setOccupe(false)
    }
  }

  return (
    <form onSubmit={envoyer} className="space-y-4">
      <ol className="text-sm text-gray-600 space-y-1 list-decimal list-inside">
        <li>Ouvrez une application d'authentification sur votre téléphone : FreeOTP, Google Authenticator, Microsoft Authenticator.</li>
        <li>Photographiez cette image, ou recopiez la clé.</li>
        <li>Saisissez le code à six chiffres que l'application affiche.</li>
      </ol>
      {donnees ? (
        <div className="text-center">
          {donnees.qr_data_uri
            ? <img src={donnees.qr_data_uri} alt="Image à photographier avec l'application d'authentification" className="w-44 h-44 mx-auto border border-gray-200 rounded-lg" />
            : <Smartphone size={40} className="mx-auto text-gray-300" />}
          <p className="text-xs text-gray-500 mt-2">Clé à recopier</p>
          <p className="font-mono text-sm text-gray-800 break-all" data-testid="cle-totp">{donnees.secret}</p>
        </div>
      ) : !erreur && <p className="text-sm text-gray-400 text-center">Préparation…</p>}
      <div>
        <label htmlFor="code-enrolement" className="block text-sm font-medium text-gray-700 mb-1.5">Code affiché par l'application</label>
        <input id="code-enrolement" inputMode="numeric" maxLength={6} value={code} autoComplete="one-time-code"
          onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
          className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-xl tracking-widest text-center font-mono focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
          placeholder="000000" />
      </div>
      {erreur && (
        <div role="alert" className="flex items-center gap-2 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2.5">
          <AlertCircle size={14} /> {erreur}
        </div>
      )}
      <button type="submit" disabled={occupe || code.length !== 6 || !donnees}
        className="w-full bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
        {occupe ? 'Vérification…' : 'Activer'}
      </button>
    </form>
  )
}

export function detail(e: unknown, defaut: string): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail
    if (typeof d === 'string') return d
  }
  return defaut
}
