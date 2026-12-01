/**
 * Panneau Historique : interventions successives sur une notice bibliographique
 * ou sur une autorité : qui a modifié quoi, quand, et quelle valeur remplace
 * quelle autre.
 *
 * Le même composant sert les deux fiches : seule change l'entité interrogée.
 * L'historique est en lecture seule ; il ne s'efface pas depuis l'interface,
 * puisque c'est aussi lui qui permet à l'entrepôt OAI-PMH d'annoncer les
 * suppressions aux moissonneurs.
 */
import { useQuery } from "@tanstack/react-query"
import axios from "axios"
import { History, User, ArrowRight } from "lucide-react"
import SortHeader from "./SortHeader"
import { useSort } from "../hooks/useSort"

interface LigneHistorique {
  id: number
  action: string
  champ: string | null
  ancienne_valeur: string | null
  nouvelle_valeur: string | null
  origine: string
  agent_id: number | null
  agent_login: string | null
  site_id?: number | null
  motif: string | null
  created_at: string
}

const LIBELLE_ACTION: Record<string, string> = {
  creation: "Création",
  modification: "Modification",
  suppression: "Suppression",
  restauration: "Restauration",
  fusion: "Fusion",
  import: "Import",
  moissonnage: "Moissonnage",
  suppression_exemplaire: "Exemplaire supprimé",
}

const LIBELLE_ORIGINE: Record<string, string> = {
  catalogage: "Saisie",
  import: "Import de fichier",
  moissonnage: "Moissonnage OAI-PMH",
  lot: "Traitement par lot",
  reprise: "Reprise de données",
  systeme: "Système",
}

const COULEUR_ACTION: Record<string, string> = {
  creation: "bg-green-50 text-green-700 border-green-200",
  modification: "bg-blue-50 text-blue-700 border-blue-200",
  suppression: "bg-red-50 text-red-700 border-red-200",
  suppression_exemplaire: "bg-orange-50 text-orange-700 border-orange-200",
  restauration: "bg-emerald-50 text-emerald-700 border-emerald-200",
  fusion: "bg-purple-50 text-purple-700 border-purple-200",
  import: "bg-gray-50 text-gray-700 border-gray-200",
  moissonnage: "bg-gray-50 text-gray-700 border-gray-200",
}

function dateLisible(valeur: string): string {
  if (!valeur) return ""
  const d = new Date(valeur)
  if (isNaN(d.getTime())) return valeur
  return d.toLocaleString("fr-FR", {
    day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  })
}

export default function HistoriquePanel(
  { entite, entiteId }: { entite: "notice" | "autorite"; entiteId: number },
) {
  const { data, isLoading, isError } = useQuery<{ total: number; lignes: LigneHistorique[] }>({
    queryKey: ["historique", entite, entiteId],
    queryFn: () => axios.get(`/api/historique/${entite}/${entiteId}`).then(r => r.data),
  })

  const lignes = data?.lignes ?? []
  const { sorted, sort, toggle } = useSort<LigneHistorique>(lignes, 'created_at', 'desc')

  if (isLoading) return <div className="p-6 text-sm text-gray-400">Chargement de l'historique…</div>
  if (isError) return <div className="p-6 text-sm text-red-600">Historique indisponible.</div>

  return (
    <div className="p-4">
      <div className="flex items-center gap-2 mb-4">
        <History size={16} className="text-primary" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-gray-800">
          Historique des modifications
        </h2>
        <span className="text-xs text-gray-400">
          {data?.total ?? 0} intervention{(data?.total ?? 0) > 1 ? "s" : ""}
        </span>
      </div>

      {lignes.length === 0 && (
        <p className="text-sm text-gray-500">
          Aucune intervention enregistrée. L'historique se remplit à partir de la
          première modification suivant la mise en service de cette fonction.
        </p>
      )}

      {lignes.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <caption className="sr-only">
              Interventions sur cette {entite === "notice" ? "notice" : "autorité"}.
              Le classement se change en activant un en-tête de colonne.
            </caption>
            <thead>
              <tr className="text-left text-gray-500 border-b border-gray-200">
                <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Intervenant" sortKey="agent_login" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Action" sortKey="action" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Champ" sortKey="champ" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Avant" sortKey="ancienne_valeur" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Après" sortKey="nouvelle_valeur" sort={sort} onSort={toggle} className="py-2 pr-3 font-medium" />
                <SortHeader label="Origine" sortKey="origine" sort={sort} onSort={toggle} className="py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {sorted.map(l => (
                <tr key={l.id} className="border-b border-gray-100 align-top">
                  <td className="py-2 pr-3 whitespace-nowrap text-gray-600">
                    {dateLisible(l.created_at)}
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap text-gray-700">
                    {l.agent_login ? (
                      <span className="inline-flex items-center gap-1">
                        <User size={12} aria-hidden="true" />{l.agent_login}
                      </span>
                    ) : (
                      <span className="text-gray-400">Automate</span>
                    )}
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    <span className={`inline-block px-2 py-0.5 rounded border text-[11px] ${COULEUR_ACTION[l.action] ?? "bg-gray-50 text-gray-700 border-gray-200"}`}>
                      {LIBELLE_ACTION[l.action] ?? l.action}
                    </span>
                  </td>
                  <td className="py-2 pr-3 font-mono text-gray-700">{l.champ ?? ""}</td>
                  <td className="py-2 pr-3 text-gray-500 max-w-[16rem] break-words">
                    {l.ancienne_valeur || <span className="text-gray-300">vide</span>}
                  </td>
                  <td className="py-2 pr-3 text-gray-800 max-w-[16rem] break-words">
                    {l.nouvelle_valeur
                      ? <span className="inline-flex items-start gap-1">
                          <ArrowRight size={12} className="mt-0.5 text-gray-300" aria-hidden="true" />
                          {l.nouvelle_valeur}
                        </span>
                      : <span className="text-gray-300">vide</span>}
                  </td>
                  <td className="py-2 text-gray-500">
                    {LIBELLE_ORIGINE[l.origine] ?? l.origine}
                    {l.motif && <div className="text-gray-400 italic">{l.motif}</div>}
                    {l.site_id != null && <div className="text-gray-400">Site {l.site_id}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
