import { Server, Terminal, Network, CheckCircle2, Info, Cpu, Key, FileCode } from 'lucide-react'

const COMMANDS = [
  { code: '99/98', label: 'SC/ACS Status',       desc: 'Négociation de session et capacités' },
  { code: '93/94', label: 'Login',                desc: 'Authentification du terminal automate' },
  { code: '23/24', label: 'Patron Status',        desc: "Statut simple d'un usager" },
  { code: '63/64', label: 'Patron Information',   desc: 'Informations complètes + listes de documents' },
  { code: '11/12', label: 'Check Out',            desc: 'Prêt : avec contrôle quota, suspension, expiration' },
  { code: '09/10', label: 'Check In',             desc: 'Retour : amendes et suspension appliquées si retard' },
  { code: '29/30', label: 'Renew',                desc: "Prolongation d'un document" },
  { code: '65/66', label: 'Renew All',            desc: "Prolongation de tous les prêts d'un usager" },
  { code: '15/16', label: 'Hold',                 desc: 'Réservation (+), annulation (−), consultation (?)' },
  { code: '17/18', label: 'Item Information',     desc: "Statut et localisation d'un exemplaire" },
  { code: '19/20', label: 'Item Status Update',   desc: "Mise à jour des propriétés d'un exemplaire" },
  { code: '01/24', label: 'Block Patron',         desc: 'Blocage de compte avec message' },
  { code: '25/26', label: 'Patron Enable',        desc: "Réactivation d'un compte suspendu" },
  { code: '35/36', label: 'End Patron Session',   desc: 'Fin de session usager' },
  { code: '37/38', label: 'Fee Paid',             desc: "Paiement d'amende : crédit portefeuille" },
  { code: '97',    label: 'Resend',               desc: 'Retransmission du dernier message' },
]

const MAPPINGS = [
  ['AA, Patron identifier', 'usagers.numero (numéro de carte)'],
  ['AB, Item identifier',   'exemplaires.code_barres'],
  ['AE, Personal name',     'usagers.prenom + nom'],
  ['AH, Due date',          'prets.date_retour_prevue'],
  ['BL, Valid patron',      'usagers.actif + date_expiration + suspension'],
  ['BV, Fee amount',        'SUM(amendes.montant) en cours'],
  ['BE, E-mail',            'usagers.email'],
  ['BF, Phone',             'usagers.telephone'],
  ['BD : Home address',      'usagers.adresse + cp + ville'],
]

const STUNNEL_CONF = `; stunnel.conf côté automate (Windows)
; Remplacer <IP_SERVEUR> par l'IP ou DNS du serveur QuadriSIGB

[sip2-quadrisigb]
accept  = 6001
connect = <IP_SERVEUR>:1995
cert    = stunnel-client.pem
client  = yes
ciphers = HIGH:!aNULL:!eNULL:!3DES`

export default function AdminSip2() {
  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Server size={22} className="text-primary" />
          SIP2 : Automates de prêt
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          ANSI/NISO Z39.70, Standard Interchange Protocol version 2, norme complète implémentée
        </p>
      </div>

      {/* Ports */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Network size={15} className="text-primary" /> Ports et accès
        </h2>
        <div className="grid grid-cols-2 gap-3">
          <div className="border border-blue-200 rounded-xl p-4 bg-blue-50">
            <div className="flex items-center justify-between mb-1">
              <span className="font-mono text-lg font-bold text-gray-800">6001</span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-100 text-blue-700">LAN</span>
            </div>
            <p className="text-sm font-medium text-gray-700">TCP plain</p>
            <p className="text-xs text-gray-400 mt-0.5">Réseau local / tests</p>
          </div>
          <div className="border border-green-200 rounded-xl p-4 bg-green-50">
            <div className="flex items-center justify-between mb-1">
              <span className="font-mono text-lg font-bold text-gray-800">1995</span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-green-100 text-green-700">WAN</span>
            </div>
            <p className="text-sm font-medium text-gray-700">TLS (stunnel)</p>
            <p className="text-xs text-gray-400 mt-0.5">Automates via Internet</p>
          </div>
        </div>
        <div className="mt-3 p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-700 flex gap-2">
          <Info size={13} className="shrink-0 mt-0.5" />
          Le certificat TLS est auto-signé, généré au premier démarrage (volume Docker <code>sip2-certs</code>).
          Pour un certificat signé CA, remplacer <code>server.pem</code> dans ce volume.
        </div>
      </div>

      {/* Credentials */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Key size={15} className="text-primary" /> Configuration (.env serveur)
        </h2>
        <div className="grid grid-cols-2 gap-3">
          {[
            { v: 'SIP2_ACS_LOGIN',      label: 'Login terminal',   def: 'sip2' },
            { v: 'SIP2_ACS_PASSWORD',   label: 'Mot de passe',     def: 'sip2' },
            { v: 'SIP2_INSTITUTION_ID', label: 'Institution ID',   def: 'QUADRISIGB' },
            { v: 'SIP2_LIBRARY_NAME',   label: 'Nom bibliothèque', def: 'QuadriSIGB' },
            { v: 'SIP2_DEFAULT_SITE',   label: 'Site par défaut',  def: '1' },
          ].map(({ v, label, def }) => (
            <div key={v} className="border border-gray-100 rounded-lg p-3">
              <p className="text-xs text-gray-400 mb-0.5">{label}</p>
              <code className="text-xs text-primary font-mono">{v}</code>
              <p className="text-xs text-gray-300 mt-0.5">défaut : {def}</p>
            </div>
          ))}
        </div>
        <div className="mt-3 p-3 bg-blue-50 border border-blue-200 rounded-xl text-xs text-blue-700 flex gap-2">
          <Info size={13} className="shrink-0 mt-0.5" />
          <span>
            <strong>PIN usager :</strong> si aucun PIN n'est configuré en base (<code>sip2_pin</code>),
            tout mot de passe est accepté pour ce champ. Pour activer la vérification PIN, définir
            le champ via la table usagers (hash bcrypt).
          </span>
        </div>
      </div>

      {/* Stunnel client */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
          <FileCode size={15} className="text-primary" /> Configuration stunnel côté automate
        </h2>
        <p className="text-xs text-gray-500 mb-3">
          À installer sur le PC connecté à l'automate (Windows). stunnel disponible sur{' '}
          <code>stunnel.net</code>.
        </p>
        <pre className="bg-gray-900 text-green-300 rounded-xl p-4 text-xs font-mono overflow-x-auto whitespace-pre">
          {STUNNEL_CONF}
        </pre>
      </div>

      {/* Commands */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Terminal size={15} className="text-primary" /> Messages SIP2 implémentés
          <span className="ml-auto text-xs bg-green-100 text-green-700 font-semibold px-2 py-0.5 rounded-full">
            {COMMANDS.length} / 16
          </span>
        </h2>
        <div className="space-y-0">
          {COMMANDS.map(({ code, label, desc }) => (
            <div key={code} className="flex items-start gap-3 py-2 border-b border-gray-50 last:border-0">
              <CheckCircle2 size={14} className="text-green-500 shrink-0 mt-0.5" />
              <code className="text-xs font-mono text-primary w-14 shrink-0">{code}</code>
              <div className="flex-1 min-w-0">
                <span className="text-sm font-medium text-gray-700">{label}</span>
                <p className="text-xs text-gray-400">{desc}</p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Mappings */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
          <Cpu size={15} className="text-primary" /> Correspondances champs SIP2 ↔ QuadriSIGB
        </h2>
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-gray-100">
              <th className="text-left pb-2 text-gray-500 font-semibold">Champ SIP2</th>
              <th className="text-left pb-2 text-gray-500 font-semibold">Données QuadriSIGB</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {MAPPINGS.map(([sip, qs]) => (
              <tr key={sip}>
                <td className="py-1.5 font-mono text-primary pr-4">{sip}</td>
                <td className="py-1.5 text-gray-600">{qs}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
