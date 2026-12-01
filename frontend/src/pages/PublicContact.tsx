import { useState } from 'react'
import axios from 'axios'
import { Send, CheckCircle2, MessageSquare } from 'lucide-react'

const CATEGORIES = [
  { value: 'pret_retour', label: 'Prêt / Retour' },
  { value: 'inscription', label: 'Inscription / Abonnement' },
  { value: 'catalogue', label: 'Catalogue / Recherche' },
  { value: 'reservation', label: 'Réservation' },
  { value: 'suggestion', label: 'Suggestion d\'achat' },
  { value: 'informatique', label: 'Problème technique' },
  { value: 'autre', label: 'Autre demande' },
]

export default function PublicContact() {
  const [form, setForm] = useState({ nom: '', email: '', categorie: 'suggestion', titre: '', description: '' })
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.titre.trim()) return
    setSending(true); setError('')
    try {
      await axios.post('/api/support/public', form)
      setSent(true)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Erreur lors de l\'envoi')
    } finally { setSending(false) }
  }

  if (sent) {
    return (
      <div className="max-w-lg mx-auto py-20 text-center">
        <CheckCircle2 size={48} className="mx-auto mb-4 text-green-500" />
        <h2 className="text-xl font-bold text-gray-900 mb-2">Demande envoyée</h2>
        <p className="text-gray-500">Merci pour votre message. Notre équipe vous répondra dans les meilleurs délais.</p>
        <button onClick={() => { setSent(false); setForm({ nom: '', email: '', categorie: 'suggestion', titre: '', description: '' }) }}
          className="mt-6 text-sm text-primary hover:underline">Envoyer une autre demande</button>
      </div>
    )
  }

  return (
    <div className="max-w-lg mx-auto py-8 px-4">
      <div className="text-center mb-8">
        <MessageSquare size={32} className="mx-auto mb-3 text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Nous contacter</h1>
        <p className="text-sm text-gray-500 mt-1">Une question, une suggestion, un problème ? Écrivez-nous.</p>
      </div>

      <form onSubmit={submit} className="bg-white rounded-2xl shadow-lg p-6 space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="contact-nom" className="block text-sm font-medium text-gray-700 mb-1">Votre nom</label>
            <input id="contact-nom" value={form.nom} onChange={e => setForm(f => ({ ...f, nom: e.target.value }))}
              placeholder="Prénom Nom"
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
          </div>
          <div>
            <label htmlFor="contact-email" className="block text-sm font-medium text-gray-700 mb-1">Email</label>
            <input id="contact-email" type="email" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))}
              placeholder="vous@email.fr"
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
          </div>
        </div>

        <div>
          <label htmlFor="contact-sujet" className="block text-sm font-medium text-gray-700 mb-1">Sujet</label>
          <select id="contact-sujet" value={form.categorie} onChange={e => setForm(f => ({ ...f, categorie: e.target.value }))}
            className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
            {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>

        <div>
          <label htmlFor="contact-titre" className="block text-sm font-medium text-gray-700 mb-1">Titre de votre demande *</label>
          <input id="contact-titre" value={form.titre} onChange={e => setForm(f => ({ ...f, titre: e.target.value }))}
            placeholder="Ex : Je n'arrive pas à prolonger mon prêt"
            required
            className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
        </div>

        <div>
          <label htmlFor="contact-details" className="block text-sm font-medium text-gray-700 mb-1">Détails</label>
          <textarea id="contact-details" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
            rows={5}
            placeholder="Décrivez votre demande…"
            className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 resize-none" />
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg px-3 py-2 text-sm text-red-600">{error}</div>
        )}

        <button type="submit" disabled={!form.titre.trim() || sending}
          className="w-full flex items-center justify-center gap-2 bg-primary text-white py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
          <Send size={15} />
          {sending ? 'Envoi en cours…' : 'Envoyer ma demande'}
        </button>

        <p className="text-xs text-gray-400 text-center">
          Vos données sont traitées uniquement pour répondre à votre demande.
        </p>
      </form>
    </div>
  )
}
