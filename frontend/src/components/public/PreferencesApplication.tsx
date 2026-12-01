import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Bell, LayoutGrid } from 'lucide-react'
import { notifier } from '../../lib/dialogue'

interface TypeAlerte { code: string; libelle: string; canaux: Record<string, boolean> }
export interface ModuleApplication { code: string; libelle: string; chemin: string; icone?: string; par_defaut?: number | boolean }

const LIBELLES_CANAUX: Record<string, string> = { email: 'Courriel', sms: 'SMS', push: 'Notification' }
const CLE_MODULES = 'portail_modules_affiches'

function octetsDepuisBase64(texte: string): Uint8Array<ArrayBuffer> {
  const brut = atob(texte.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(texte.length / 4) * 4, '='))
  const octets = new Uint8Array(new ArrayBuffer(brut.length))
  for (let i = 0; i < brut.length; i += 1) octets[i] = brut.charCodeAt(i)
  return octets
}

function base64Url(cle: ArrayBuffer | null): string {
  return cle ? btoa(String.fromCharCode(...new Uint8Array(cle))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') : ''
}

/** Réglage des alertes type par type, canal par canal, et abonnement de cet appareil aux notifications. */
export function NotificationsLecteur({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [types, setTypes] = useState<TypeAlerte[]>([])
  const [abonne, setAbonne] = useState(false)
  const [occupe, setOccupe] = useState(false)
  const { data: cle } = useQuery<{ actif: boolean; cle: string | null }>({
    queryKey: ['web-push-cle'],
    queryFn: () => axios.get('/api/public/web-push/cle').then(r => r.data),
  })
  const pris = typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window

  useEffect(() => {
    axios.get('/api/public/mon-compte/alertes-reglage', { headers }).then(r => setTypes(r.data.types)).catch(() => {})
    if (pris) {
      navigator.serviceWorker.ready.then(reg => reg.pushManager.getSubscription()).then(s => setAbonne(!!s)).catch(() => {})
    }
  }, [token])

  async function basculer(type: string, canal: string, actif: boolean) {
    setTypes(t => t.map(x => x.code === type ? { ...x, canaux: { ...x.canaux, [canal]: actif } } : x))
    try {
      await axios.put('/api/public/mon-compte/alertes-reglage', { type_alerte: type, canal, actif }, { headers })
    } catch { notifier("Le réglage n'a pas pu être enregistré.", 'erreur') }
  }

  async function abonner() {
    if (!cle?.cle) return
    setOccupe(true)
    try {
      const permission = await Notification.requestPermission()
      if (permission !== 'granted') {
        notifier("Votre navigateur refuse les notifications : autorisez-les dans ses réglages pour ce site.", 'erreur')
        return
      }
      const reg = await navigator.serviceWorker.ready
      const s = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: octetsDepuisBase64(cle.cle) })
      await axios.post('/api/public/mon-compte/web-push',
        { endpoint: s.endpoint, p256dh: base64Url(s.getKey('p256dh')), auth: base64Url(s.getKey('auth')) }, { headers })
      setAbonne(true)
      notifier('Cet appareil recevra vos notifications.', 'succes')
    } catch (e: any) {
      notifier(e?.response?.data?.detail || "L'abonnement de cet appareil a échoué.", 'erreur')
    } finally { setOccupe(false) }
  }

  async function desabonner() {
    setOccupe(true)
    try {
      const reg = await navigator.serviceWorker.ready
      const s = await reg.pushManager.getSubscription()
      if (s) {
        await axios.post('/api/public/mon-compte/web-push/retirer', { endpoint: s.endpoint }, { headers })
        await s.unsubscribe()
      }
      setAbonne(false)
    } catch { notifier('Le retrait de cet appareil a échoué.', 'erreur') } finally { setOccupe(false) }
  }

  async function essayer() {
    try {
      const r = await axios.post('/api/public/mon-compte/web-push/essai', {}, { headers })
      notifier(r.data?.envoyes ? 'Notification envoyée.' : "Aucune notification n'a pu partir.", r.data?.envoyes ? 'succes' : 'erreur')
    } catch (e: any) { notifier(e?.response?.data?.detail || "L'essai a échoué.", 'erreur') }
  }

  if (types.length === 0) return null
  const canaux = Object.keys(types[0].canaux)
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-notifications">
      <h2 id="sec-notifications" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1">
        <Bell size={16} className="text-primary" aria-hidden /> Mes notifications
      </h2>
      <p className="text-xs text-gray-600 mb-3">Choisissez ce que vous souhaitez recevoir, et par quel moyen.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th scope="col" className="text-left text-xs font-semibold text-gray-600 pb-2">Alerte</th>
              {canaux.map(c => <th key={c} scope="col" className="text-center text-xs font-semibold text-gray-600 pb-2 px-2">{LIBELLES_CANAUX[c] ?? c}</th>)}
            </tr>
          </thead>
          <tbody>
            {types.map(t => (
              <tr key={t.code} className="border-t border-gray-50">
                <td className="py-2 text-gray-800">{t.libelle}</td>
                {canaux.map(c => (
                  <td key={c} className="py-2 px-2 text-center">
                    <input type="checkbox" checked={!!t.canaux[c]} aria-label={`${t.libelle} : ${LIBELLES_CANAUX[c] ?? c}`}
                      onChange={e => basculer(t.code, c, e.target.checked)} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {cle?.actif && (pris ? (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {abonne ? (
            <>
              <span className="text-xs text-green-700 font-medium">Cet appareil reçoit les notifications.</span>
              <button onClick={essayer} className="text-xs font-medium text-primary border border-primary/30 px-3 py-1.5 rounded-lg hover:bg-primary/5">Envoyer un essai</button>
              <button onClick={desabonner} disabled={occupe} className="text-xs font-medium text-gray-700 border border-gray-300 px-3 py-1.5 rounded-lg hover:bg-gray-50 disabled:opacity-50">Retirer cet appareil</button>
            </>
          ) : (
            <button onClick={abonner} disabled={occupe} className="text-xs font-medium text-white bg-primary px-3 py-1.5 rounded-lg hover:bg-primary/90 disabled:opacity-50">Activer sur cet appareil</button>
          )}
        </div>
      ) : (
        <p className="mt-3 text-xs text-gray-600">Ce navigateur ne reçoit pas les notifications. Sur iPhone, installez d'abord l'application sur l'écran d'accueil.</p>
      ))}
    </section>
  )
}

/** Modules affichés : le choix du lecteur connecté suit son compte, celui d'un visiteur reste sur l'appareil. */
export function useModulesAffiches(token: string | null): ModuleApplication[] {
  const { data: modules = [] } = useQuery<ModuleApplication[]>({
    queryKey: ['application-modules'],
    queryFn: () => axios.get('/api/public/application/modules').then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })
  const { data: preferences } = useQuery<{ modules?: string[] | null }>({
    queryKey: ['mon-compte-preferences', token],
    queryFn: () => axios.get('/api/public/mon-compte/preferences', { headers: { Authorization: `Bearer ${token}` } }).then(r => r.data),
    enabled: !!token,
    retry: false,
  })
  let local: string[] | null = null
  try { local = JSON.parse(localStorage.getItem(CLE_MODULES) ?? 'null') } catch { local = null }
  const choix = preferences?.modules ?? (token ? null : local)
  return choix ? modules.filter(m => choix.includes(m.code)) : modules.filter(m => m.par_defaut)
}

export function ModulesLecteur({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const clientRequetes = useQueryClient()
  const [modules, setModules] = useState<ModuleApplication[]>([])
  const [choisis, setChoisis] = useState<string[]>([])
  useEffect(() => {
    Promise.all([
      axios.get('/api/public/application/modules'),
      axios.get('/api/public/mon-compte/preferences', { headers }),
    ]).then(([m, p]) => {
      setModules(m.data)
      setChoisis(p.data.modules ?? m.data.filter((x: ModuleApplication) => x.par_defaut).map((x: ModuleApplication) => x.code))
    }).catch(() => {})
  }, [token])
  async function basculer(code: string) {
    const suite = choisis.includes(code) ? choisis.filter(c => c !== code) : [...choisis, code]
    setChoisis(suite)
    try {
      await axios.put('/api/public/mon-compte/preferences', { modules: suite }, { headers })
      // La barre du bas lit ces préférences : elle suit le choix sans attendre un rechargement.
      clientRequetes.setQueryData(['mon-compte-preferences', token], (avant: object | undefined) => ({ ...avant, modules: suite }))
    } catch { notifier("Le choix n'a pas pu être enregistré.", 'erreur') }
  }
  if (modules.length === 0) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-modules">
      <h2 id="sec-modules" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1">
        <LayoutGrid size={16} className="text-primary" aria-hidden /> Modules de l'application
      </h2>
      <p className="text-xs text-gray-600 mb-3">Sur téléphone, la barre du bas présente les modules que vous cochez ici.</p>
      <div className="flex flex-wrap gap-3">
        {modules.map(m => (
          <label key={m.code} className="flex items-center gap-1.5 text-sm text-gray-700">
            <input type="checkbox" checked={choisis.includes(m.code)} onChange={() => basculer(m.code)} /> {m.libelle}
          </label>
        ))}
      </div>
    </section>
  )
}
