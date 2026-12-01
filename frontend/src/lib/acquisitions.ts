import axios from 'axios'
import { useQuery } from '@tanstack/react-query'

/** Texte lisible d'une erreur d'API : le détail du serveur, à défaut un message général. */
export function messageErreur(e: unknown): string {
  const detail = (e as any)?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return 'Cette opération a échoué. Réessayez, ou prévenez votre administrateur si le défaut persiste.'
}

/** Télécharge un fichier protégé : le navigateur n'envoie pas le jeton sur un simple lien. */
export async function telecharger(url: string, params: Record<string, unknown>, nom: string) {
  const r = await axios.get(url, { params, responseType: 'blob' })
  const lien = document.createElement('a')
  const adresse = URL.createObjectURL(r.data)
  lien.href = adresse
  lien.download = nom
  document.body.appendChild(lien)
  lien.click()
  lien.remove()
  setTimeout(() => URL.revokeObjectURL(adresse), 2000)
}

/** Lignes budgétaires de l'exercice courant, à plat quelle que soit la forme que l'API leur donne. */
export function useLignesBudgetaires(): any[] {
  const annee = new Date().getFullYear()
  const { data = [] } = useQuery<any[]>({
    queryKey: ['lignes-budgetaires', annee],
    queryFn: () => axios.get('/api/poldoc/enveloppes', { params: { annee } })
      .then(r => (Array.isArray(r.data) ? r.data : r.data?.flat ?? r.data?.enveloppes ?? r.data?.items ?? []))
      .catch(() => []),
  })
  return data
}
