import { useId, useMemo, useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import axios from "axios"
import { Trash2, BookOpen, Users, Package, UserCheck, Plus, Globe, Combine } from "lucide-react"
import { demander } from '../lib/dialogue'

const TYPE_ICONS: Record<string, any> = {
  notice: BookOpen, usager: Users, exemplaire: Package, autorite: UserCheck
}
const TYPE_LABELS: Record<string, string> = {
  notice: "Notices", usager: "Usagers", exemplaire: "Exemplaires", autorite: "Autorités"
}
const TYPE_COLORS: Record<string, string> = {
  notice: "bg-blue-50 text-blue-700", usager: "bg-green-50 text-green-700",
  exemplaire: "bg-amber-50 text-amber-700", autorite: "bg-purple-50 text-purple-700"
}

export default function PanierList() {
  const qc = useQueryClient()
  const [creating, setCreating] = useState<string | null>(null)
  const [newName, setNewName] = useState("")

  const { data: paniers = [], isLoading } = useQuery({
    queryKey: ["paniers"],
    queryFn: () => axios.get("/api/paniers").then(r => r.data),
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/paniers/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["paniers"] }),
  })

  const createMut = useMutation({
    mutationFn: (data: { nom: string; type_entite: string }) => axios.post("/api/paniers", data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["paniers"] }); setNewName(""); setCreating(null) },
  })

  const publicMut = useMutation({
    mutationFn: ({ id, public_site, titre_public }: { id: number; public_site: boolean; titre_public?: string }) =>
      axios.patch(`/api/paniers/${id}/public`, { public_site, titre_public }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["paniers"] }),
  })

  const grouped = (["notice", "usager", "exemplaire", "autorite"] as const).map(t => ({
    type: t,
    items: paniers.filter((p: any) => p.type_entite === t)
  }))

  return (
    <div className="p-8 max-w-5xl">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Paniers</h1>
        <p className="text-sm text-gray-500 mt-1">Sélections enregistrées pour actions en masse</p>
      </div>

      {isLoading ? (
        <div className="text-gray-400 text-sm">Chargement…</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {grouped.map(({ type, items }) => {
            const Icon = TYPE_ICONS[type]
            return (
              <div key={type} className="bg-white rounded-2xl shadow-card p-5">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    <span className={`p-1.5 rounded-lg ${TYPE_COLORS[type]}`}>
                      <Icon size={15} />
                    </span>
                    <h2 className="font-semibold text-gray-800">{TYPE_LABELS[type]}</h2>
                  </div>
                  <button onClick={() => setCreating(creating === type ? null : type)}
                    className="flex items-center gap-1 text-xs text-primary hover:text-primary/80 font-medium">
                    <Plus size={13} /> Nouveau
                  </button>
                </div>

                {creating === type && (
                  <div className="flex gap-2 mb-3">
                    <input autoFocus value={newName} onChange={e => setNewName(e.target.value)}
                      onKeyDown={e => { if (e.key === "Enter") createMut.mutate({ nom: newName, type_entite: type }); if (e.key === "Escape") setCreating(null) }}
                      placeholder="Nom du panier…"
                      className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary" />
                    <button onClick={() => createMut.mutate({ nom: newName, type_entite: type })}
                      className="px-3 py-1.5 bg-primary text-white rounded-lg text-sm">Créer</button>
                  </div>
                )}

                {items.length === 0 ? (
                  <p className="text-sm text-gray-400 italic py-2">Aucun panier</p>
                ) : (
                  <div className="space-y-1">
                    {items.map((p: any) => (
                      <div key={p.id} className="rounded-lg hover:bg-gray-50 group">
                        <div className="flex items-center justify-between px-3 py-2.5">
                          <Link to={`/paniers/${p.id}`} className="flex-1 min-w-0">
                            <p className="text-sm font-medium text-gray-800 truncate">{p.nom}</p>
                            <p className="text-xs text-gray-400 mt-0.5">{p.nb_items} élément{p.nb_items !== 1 ? "s" : ""}</p>
                          </Link>
                          <div className="flex items-center gap-1">
                            {type === 'notice' && (
                              <button
                                onClick={() => publicMut.mutate({ id: p.id, public_site: !p.public_site, titre_public: p.titre_public })}
                                title={p.public_site ? "Visible sur le site public" : "Masqué du site public"}
                                className={`p-1.5 rounded transition-colors ${p.public_site ? 'text-green-500 bg-green-50' : 'text-gray-300 hover:text-gray-500'}`}>
                                <Globe size={13} />
                              </button>
                            )}
                            <button onClick={async () => { if (await demander(`Supprimer le panier «${p.nom}» ?`)) deleteMut.mutate(p.id) }}
                              className="opacity-0 group-hover:opacity-100 p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500 transition-all">
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                        {type === 'notice' && p.public_site && (
                          <div className="px-3 pb-2.5 -mt-1">
                            <input
                              value={p.titre_public ?? ''}
                              onChange={e => publicMut.mutate({ id: p.id, public_site: true, titre_public: e.target.value })}
                              placeholder="Titre affiché sur le site (ex : Nouveautés)"
                              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary/30 text-gray-700 placeholder-gray-300"
                            />
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      <Combinaison paniers={paniers} />
    </div>
  )
}

/**
 * Combinaison de deux paniers de même nature.
 *
 * Les trois opérateurs répondent à trois besoins de terrain : l'intersection
 * pour croiser deux critères qu'aucune recherche ne sait exprimer d'un coup,
 * la réunion pour rassembler des listes venues de plusieurs services, la
 * différence pour retirer d'un inventaire ce qui a déjà été traité. Le résultat
 * va dans un nouveau panier : les deux listes d'origine restent intactes, ce
 * qui permet de recommencer avec un autre opérateur.
 */

interface PanierResume { id: number; nom: string; type_entite: string; nb_items: number }

const OPERATEURS = [
  { cle: "et", libelle: "ET", aide: "Garder les éléments présents dans les deux paniers" },
  { cle: "ou", libelle: "OU", aide: "Réunir les deux paniers, sans doublon" },
  { cle: "sauf", libelle: "SAUF", aide: "Retirer du premier panier ce que porte le second" },
]

function Combinaison({ paniers }: { paniers: PanierResume[] }) {
  const uid = useId()
  const qc = useQueryClient()
  const [gauche, setGauche] = useState("")
  const [operateur, setOperateur] = useState("et")
  const [droite, setDroite] = useState("")
  const [nom, setNom] = useState("")

  const parId = useMemo(
    () => Object.fromEntries(paniers.map(p => [String(p.id), p])) as Record<string, PanierResume>,
    [paniers])
  const nature = parId[gauche]?.type_entite

  // Le second panier n'est proposé que dans la même nature d'objet : combiner
  // des notices avec des usagers produirait une liste qui ne désigne rien.
  const candidatsDroite = paniers.filter(p => p.type_entite === nature && String(p.id) !== gauche)

  const apercu = useQuery({
    queryKey: ["panier-combinaison", gauche, droite, operateur],
    queryFn: () => axios.post("/api/paniers/combiner", {
      panier_a_id: Number(gauche), panier_b_id: Number(droite), operateur, dry_run: true,
    }).then(r => r.data),
    enabled: !!gauche && !!droite,
  })

  const combiner = useMutation({
    mutationFn: () => axios.post("/api/paniers/combiner", {
      panier_a_id: Number(gauche), panier_b_id: Number(droite), operateur,
      nom: nom.trim() || undefined,
    }).then(r => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["paniers"] })
      setNom("")
    },
  })

  const pret = !!gauche && !!droite
  const aide = OPERATEURS.find(o => o.cle === operateur)?.aide

  return (
    <section className="bg-white rounded-2xl shadow-card p-5 mt-6" aria-labelledby={`${uid}-titre`}>
      <div className="flex items-center gap-2 mb-1">
        <span className="p-1.5 rounded-lg bg-primary/10 text-primary"><Combine size={15} /></span>
        <h2 id={`${uid}-titre`} className="font-semibold text-gray-800">Combiner deux paniers</h2>
      </div>
      <p className="text-sm text-gray-500 mb-4">
        Deux paniers de même nature produisent un troisième panier. Les deux paniers
        d'origine ne sont pas modifiés.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div>
          <label htmlFor={`${uid}-gauche`} className="text-xs text-gray-500 mb-1 block">Premier panier</label>
          <select id={`${uid}-gauche`} value={gauche}
            onChange={e => { setGauche(e.target.value); setDroite("") }}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">Choisir</option>
            {paniers.map(p => (
              <option key={p.id} value={p.id}>{p.nom} ({TYPE_LABELS[p.type_entite]}, {p.nb_items})</option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor={`${uid}-operateur`} className="text-xs text-gray-500 mb-1 block">Opérateur</label>
          <select id={`${uid}-operateur`} value={operateur} onChange={e => setOperateur(e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            {OPERATEURS.map(o => <option key={o.cle} value={o.cle}>{o.libelle}</option>)}
          </select>
        </div>

        <div>
          <label htmlFor={`${uid}-droite`} className="text-xs text-gray-500 mb-1 block">Second panier</label>
          <select id={`${uid}-droite`} value={droite} onChange={e => setDroite(e.target.value)}
            disabled={!gauche}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary disabled:opacity-40">
            <option value="">{gauche ? " : Choisir : " : "Choisir d'abord le premier"}</option>
            {candidatsDroite.map(p => (
              <option key={p.id} value={p.id}>{p.nom} ({p.nb_items})</option>
            ))}
          </select>
        </div>
      </div>

      <p className="text-xs text-gray-400 mt-2">{aide}</p>

      <div className="mt-3">
        <label htmlFor={`${uid}-nom`} className="text-xs text-gray-500 mb-1 block">
          Nom du panier produit (facultatif)
        </label>
        <input id={`${uid}-nom`} value={nom} onChange={e => setNom(e.target.value)}
          placeholder={pret
            ? `${parId[gauche]?.nom} ${OPERATEURS.find(o => o.cle === operateur)?.libelle} ${parId[droite]?.nom}`
            : "Déduit des deux paniers si laissé vide"}
          className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
      </div>

      <div className="flex items-center gap-3 mt-4">
        <button onClick={() => combiner.mutate()} disabled={!pret || combiner.isPending}
          className="bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-40">
          {combiner.isPending ? "Création…" : "Créer le panier"}
        </button>
        {/* Le décompte est calculé avant toute écriture : l'agent voit ce que
            l'opérateur produit avant de créer quoi que ce soit. */}
        {pret && apercu.data && (
          <span className="text-sm text-gray-500">
            {apercu.data.total} élément{apercu.data.total > 1 ? "s" : ""} dans le résultat
          </span>
        )}
      </div>

      {combiner.isError && (
        <p className="mt-3 text-sm text-red-600">
          {(combiner.error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
            ?? "La combinaison a échoué."}
        </p>
      )}
      {combiner.isSuccess && combiner.data && (
        <p className="mt-3 text-sm text-green-700">
          Panier «&nbsp;{combiner.data.nom}&nbsp;» créé avec {combiner.data.nb_items} élément
          {combiner.data.nb_items > 1 ? "s" : ""}.{" "}
          <Link to={`/paniers/${combiner.data.id}`} className="underline">L'ouvrir</Link>
        </p>
      )}
    </section>
  )
}
