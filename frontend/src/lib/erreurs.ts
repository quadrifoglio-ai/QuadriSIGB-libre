import axios from 'axios'
import { api } from './api'

interface ErreurDeChamp {
  loc?: (string | number)[]
  msg?: string
}

// Le serveur détaille une saisie refusée sous forme de liste : les écrans attendent un texte,
// et React s'arrête net s'il reçoit un objet à afficher.
export function detailLisible(detail: unknown): unknown {
  if (!Array.isArray(detail)) return detail
  const champs = (detail as ErreurDeChamp[])
    .map(d => d?.loc?.[d.loc.length - 1])
    .filter(c => c !== undefined && c !== 'body')
  return champs.length > 0
    ? `Valeur invalide dans le formulaire : ${[...new Set(champs)].join(', ')}.`
    : 'Valeur invalide dans le formulaire.'
}

function normaliser(erreur: any) {
  if (erreur?.response?.data?.detail !== undefined) {
    erreur.response.data.detail = detailLisible(erreur.response.data.detail)
  }
  return Promise.reject(erreur)
}

axios.interceptors.response.use(undefined, normaliser)
api.interceptors.response.use(undefined, normaliser)
