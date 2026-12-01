import { useEditor, EditorContent, Editor } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Link from '@tiptap/extension-link'
import { Image } from '@tiptap/extension-image'
import { Table } from '@tiptap/extension-table'
import { TableRow } from '@tiptap/extension-table-row'
import { TableHeader } from '@tiptap/extension-table-header'
import { TableCell } from '@tiptap/extension-table-cell'
import {
  Bold, Italic, Heading2, Heading3, List, ListOrdered,
  Link as LinkIcon, Unlink, Undo2, Redo2, Quote, Pilcrow,
  Image as ImageIcon, Minus, Table as TableIcon, ImagePlus,
  Trash2, Plus, Columns, Rows, Code2, Video,
  ChevronsDown, LayoutGrid, Underline as UnderlineIcon, AlignLeft, AlignCenter, AlignRight, AlignJustify, Palette, Paperclip,
} from 'lucide-react'
import { Alignement, CouleurTexte, MediaHeberge } from './tiptapExtras'
import { notifier, saisir } from '../lib/dialogue'
import { useEffect, useRef, useState } from 'react'
import axios from 'axios'

interface Props {
  value: string
  onChange: (html: string) => void
  placeholder?: string
  minHeight?: string
}

function ToolbarButton({ onClick, active, title, children, disabled }: {
  onClick: () => void; active?: boolean; title: string; children: React.ReactNode; disabled?: boolean
}) {
  return (
    <button
      type="button"
      onMouseDown={e => e.preventDefault()}
      onClick={onClick}
      title={title}
      disabled={disabled}
      className={`p-1.5 rounded-md hover:bg-gray-100 disabled:opacity-30 disabled:hover:bg-transparent ${
        active ? 'bg-primary/10 text-primary' : 'text-gray-500'
      }`}
    >
      {children}
    </button>
  )
}

function Toolbar({ editor, sourceMode, onToggleSource }: { editor: Editor; sourceMode: boolean; onToggleSource: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null)

  const documentRef = useRef<HTMLInputElement>(null)

  async function deposerDocument(e: React.ChangeEvent<HTMLInputElement>) {
    const fichier = e.target.files?.[0]
    e.target.value = ''
    if (!fichier) return
    const corps = new FormData()
    corps.append('file', fichier)
    try {
      const r = await axios.post('/api/admin/site-public/documents', corps)
      const genre = /^video\//.test(r.data.content_type) ? 'video' : /^audio\//.test(r.data.content_type) ? 'audio' : null
      if (genre) editor.chain().focus().insertContent([{ type: 'mediaHeberge', attrs: { genre, src: r.data.url } }, { type: 'paragraph' }]).run()
      else editor.chain().focus().insertContent(`<a href="${r.data.url}">${fichier.name.replace(/[<>&"]/g, '')}</a> `).run()
    } catch (err: any) {
      notifier(err?.response?.data?.detail || "Le dépôt du document a échoué.", 'erreur')
    }
  }

  const setLink = async () => {
    const prev = editor.getAttributes('link').href
    const url = await saisir('Adresse du lien (laisser vide pour retirer)', prev || 'https://')
    if (url === null) return
    if (url === '') {
      editor.chain().focus().unsetLink().run()
      return
    }
    editor.chain().focus().extendMarkRange('link').setLink({ href: url }).run()
  }

  const insertImageFromUrl = async () => {
    const url = await saisir("Adresse de l'image (https:// ou /uploads/…)", 'https://')
    if (!url || url === 'https://') return
    editor.chain().focus().setImage({ src: url, alt: '' }).run()
  }

  const insertAccordion = async () => {
    const titre = (await saisir('Titre de la section repliable', 'Question fréquente')) || 'Section'
    const html = `<details><summary>${titre.replace(/</g, '&lt;')}</summary><p>Contenu de la section. Cliquez ici pour le modifier.</p></details>`
    editor.chain().focus().insertContent(html).run()
  }

  const insertFaq = async () => {
    const raw = await saisir('Saisissez les questions séparées par un retour à la ligne', "Comment s'inscrire ?\nQuels sont les horaires ?\nComment réserver un document ?", true)
    if (!raw) return
    const questions = raw.split('\n').map(s => s.trim()).filter(Boolean)
    if (questions.length === 0) return
    const html = `<div class="cms-faq">${questions.map(q =>
      `<details><summary>${q.replace(/</g, '&lt;')}</summary><p>Réponse à la question. Modifiez ce texte.</p></details>`
    ).join('')}</div>`
    editor.chain().focus().insertContent(html).run()
  }

  const insertTabs = async () => {
    const raw = await saisir('Titres des onglets, séparés par des virgules', 'Présentation, Conditions, Contact')
    if (!raw) return
    const tabs = raw.split(',').map(s => s.trim()).filter(Boolean)
    if (tabs.length < 2) {
      notifier('Au moins 2 onglets sont nécessaires.', 'erreur')
      return
    }
    const html = `<div class="cms-tabs">${tabs.map(t =>
      `<div data-tab="${t.replace(/"/g, '&quot;')}"><p>Contenu de l'onglet « ${t.replace(/</g, '&lt;')} ». Modifiez ce texte.</p></div>`
    ).join('')}</div>`
    editor.chain().focus().insertContent(html).run()
  }

  const insertIframe = async () => {
    const raw = await saisir("Adresse d'intégration (YouTube, Vimeo, Dailymotion, formulaire Google ou Framaforms, OpenStreetMap, uMap…)", 'https://')
    if (!raw || raw === 'https://') return
    let src = raw.trim()
    // YouTube watch URL → embed URL
    const ytMatch = src.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/)([\w-]+)/)
    if (ytMatch) src = `https://www.youtube.com/embed/${ytMatch[1]}`
    // Vimeo direct URL → player URL
    const vimeoMatch = src.match(/vimeo\.com\/(\d+)/)
    if (vimeoMatch) src = `https://player.vimeo.com/video/${vimeoMatch[1]}`
    const html = `<div class="iframe-wrapper"><iframe src="${src.replace(/"/g, '&quot;')}" loading="lazy" allowfullscreen></iframe></div>`
    editor.chain().focus().insertContent(html).run()
  }

  const insertGallery = async () => {
    const fileInput = document.createElement('input')
    fileInput.type = 'file'
    fileInput.accept = 'image/*'
    fileInput.multiple = true
    fileInput.onchange = async () => {
      const files = Array.from(fileInput.files || [])
      if (files.length === 0) return
      const urls: string[] = []
      for (const file of files) {
        const fd = new FormData()
        fd.append('file', file)
        try {
          const r = await axios.post('/api/admin/site-public/upload-image', fd)
          urls.push(r.data.url)
        } catch { /* skip */ }
      }
      if (urls.length === 0) return
      const html = `<div class="cms-gallery">${urls.map(u => `<img src="${u}" alt="" />`).join('')}</div>`
      editor.chain().focus().insertContent(html).run()
    }
    fileInput.click()
  }

  const handleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    try {
      const r = await axios.post('/api/admin/site-public/upload-image', fd)
      editor.chain().focus().setImage({ src: r.data.url, alt: '' }).run()
    } catch {
      notifier("Le dépôt de l'image a échoué.", 'erreur')
    } finally {
      e.target.value = ''
    }
  }

  const inTable = editor.isActive('table')

  return (
    <div className="flex items-center gap-0.5 px-2 py-1.5 border-b border-gray-100 bg-gray-50/60 flex-wrap">
      <ToolbarButton onClick={() => editor.chain().focus().setParagraph().run()}
        active={editor.isActive('paragraph') && !editor.isActive('heading')} title="Paragraphe">
        <Pilcrow size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()}
        active={editor.isActive('heading', { level: 2 })} title="Titre">
        <Heading2 size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()}
        active={editor.isActive('heading', { level: 3 })} title="Sous-titre">
        <Heading3 size={14} />
      </ToolbarButton>
      <span className="w-px h-5 bg-gray-200 mx-1" />
      <ToolbarButton onClick={() => editor.chain().focus().toggleBold().run()}
        active={editor.isActive('bold')} title="Gras (Ctrl+B)">
        <Bold size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleItalic().run()}
        active={editor.isActive('italic')} title="Italique (Ctrl+I)">
        <Italic size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleUnderline().run()}
        active={editor.isActive('underline')} title="Souligné (Ctrl+U)">
        <UnderlineIcon size={14} />
      </ToolbarButton>
      <label title="Couleur du texte" className="p-1.5 rounded-md hover:bg-gray-100 text-gray-500 cursor-pointer inline-flex items-center gap-0.5">
        <Palette size={14} />
        <input type="color" aria-label="Couleur du texte" className="w-4 h-4 border-0 p-0 bg-transparent cursor-pointer"
          onChange={e => editor.chain().focus().poserCouleur(e.target.value).run()} />
      </label>
      <ToolbarButton onClick={() => editor.chain().focus().retirerCouleur().run()} title="Retirer la couleur"
        disabled={!editor.isActive('couleurTexte')}>
        <span className="text-xs font-bold leading-none line-through">A</span>
      </ToolbarButton>
      <span className="w-px h-5 bg-gray-200 mx-1" />
      <ToolbarButton onClick={() => editor.chain().focus().poserAlignement('left').run()} title="Aligner à gauche"><AlignLeft size={14} /></ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().poserAlignement('center').run()} title="Centrer"><AlignCenter size={14} /></ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().poserAlignement('right').run()} title="Aligner à droite"><AlignRight size={14} /></ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().poserAlignement('justify').run()} title="Justifier"><AlignJustify size={14} /></ToolbarButton>
      <span className="w-px h-5 bg-gray-200 mx-1" />
      <ToolbarButton onClick={() => editor.chain().focus().toggleBulletList().run()}
        active={editor.isActive('bulletList')} title="Liste à puces">
        <List size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleOrderedList().run()}
        active={editor.isActive('orderedList')} title="Liste numérotée">
        <ListOrdered size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().toggleBlockquote().run()}
        active={editor.isActive('blockquote')} title="Citation">
        <Quote size={14} />
      </ToolbarButton>
      <span className="w-px h-5 bg-gray-200 mx-1" />
      <ToolbarButton onClick={setLink} active={editor.isActive('link')} title="Lien">
        <LinkIcon size={14} />
      </ToolbarButton>
      {editor.isActive('link') && (
        <ToolbarButton onClick={() => editor.chain().focus().unsetLink().run()} title="Retirer le lien">
          <Unlink size={14} />
        </ToolbarButton>
      )}
      <span className="w-px h-5 bg-gray-200 mx-1" />
      <ToolbarButton onClick={() => fileRef.current?.click()} title="Insérer une image (depuis votre ordinateur)">
        <ImagePlus size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={insertImageFromUrl} title="Insérer une image par URL">
        <ImageIcon size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={insertGallery} title="Insérer une galerie d'images (upload multiple)">
        <span className="text-xs font-bold leading-none">G</span>
      </ToolbarButton>
      <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={handleImageUpload} />
      <ToolbarButton onClick={() => documentRef.current?.click()} title="Joindre un document (PDF, bureautique, audio, vidéo…)">
        <Paperclip size={14} />
      </ToolbarButton>
      <input ref={documentRef} type="file" className="hidden" onChange={deposerDocument} />
      <ToolbarButton onClick={() => editor.chain().focus().setHorizontalRule().run()} title="Séparateur horizontal">
        <Minus size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={insertIframe} title="Intégrer une vidéo ou un formulaire (YouTube, Vimeo, Dailymotion, Framaforms, OpenStreetMap…)">
        <Video size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={insertAccordion} title="Section repliable (accordéon)">
        <ChevronsDown size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={insertFaq} title="Bloc FAQ (questions / réponses)">
        <span className="text-xs font-bold leading-none">FAQ</span>
      </ToolbarButton>
      <ToolbarButton onClick={insertTabs} title="Onglets">
        <LayoutGrid size={14} />
      </ToolbarButton>
      <ToolbarButton
        onClick={() => editor.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
        title="Insérer un tableau (3×3)">
        <TableIcon size={14} />
      </ToolbarButton>
      {inTable && (
        <>
          <span className="w-px h-5 bg-gray-200 mx-1" />
          <ToolbarButton onClick={() => editor.chain().focus().addColumnAfter().run()} title="Ajouter une colonne">
            <Columns size={14} />
            <Plus size={9} className="-ml-1" />
          </ToolbarButton>
          <ToolbarButton onClick={() => editor.chain().focus().addRowAfter().run()} title="Ajouter une ligne">
            <Rows size={14} />
            <Plus size={9} className="-ml-1" />
          </ToolbarButton>
          <ToolbarButton onClick={() => editor.chain().focus().deleteTable().run()} title="Supprimer le tableau">
            <TableIcon size={14} />
            <Trash2 size={9} className="-ml-1" />
          </ToolbarButton>
        </>
      )}
      <span className="flex-1" />
      <ToolbarButton onClick={onToggleSource} active={sourceMode}
        title={sourceMode ? 'Revenir à l\'éditeur visuel' : 'Éditer le code HTML brut'}>
        <Code2 size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().undo().run()}
        disabled={!editor.can().undo() || sourceMode} title="Annuler (Ctrl+Z)">
        <Undo2 size={14} />
      </ToolbarButton>
      <ToolbarButton onClick={() => editor.chain().focus().redo().run()}
        disabled={!editor.can().redo() || sourceMode} title="Rétablir (Ctrl+Maj+Z)">
        <Redo2 size={14} />
      </ToolbarButton>
    </div>
  )
}

export default function RichTextEditor({ value, onChange, placeholder, minHeight = '120px' }: Props) {
  const [sourceMode, setSourceMode] = useState(false)
  const [sourceDraft, setSourceDraft] = useState(value || '')
  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [2, 3] } }),
      Link.configure({
        openOnClick: false,
        autolink: true,
        HTMLAttributes: { rel: 'noopener noreferrer', target: '_blank', class: 'text-primary underline' },
      }),
      Image.configure({
        inline: false,
        allowBase64: false,
        HTMLAttributes: { class: 'rounded-lg max-w-full h-auto my-2' },
      }),
      Table.configure({ resizable: false, HTMLAttributes: { class: 'cms-table' } }),
      TableRow,
      TableHeader,
      TableCell,
      CouleurTexte,
      Alignement,
      MediaHeberge,
    ],
    content: value || '',
    onUpdate: ({ editor }) => {
      const html = editor.getHTML()
      onChange(html === '<p></p>' ? '' : html)
    },
    editorProps: {
      attributes: {
        class: 'prose-cms focus:outline-none px-4 py-3 text-sm leading-relaxed',
        style: `min-height: ${minHeight}`,
        'data-placeholder': placeholder ?? '',
      },
    },
  })

  useEffect(() => {
    if (!editor) return
    const current = editor.getHTML()
    const incoming = value || ''
    const normalized = current === '<p></p>' ? '' : current
    if (normalized !== incoming) {
      editor.commands.setContent(incoming, { emitUpdate: false })
    }
  }, [value, editor])

  if (!editor) return null

  const toggleSource = () => {
    if (sourceMode) {
      // Sortie du mode source : on injecte le HTML édité dans TipTap
      editor.commands.setContent(sourceDraft, { emitUpdate: true })
      setSourceMode(false)
    } else {
      // Entrée en mode source : on récupère le HTML courant
      const html = editor.getHTML()
      setSourceDraft(html === '<p></p>' ? '' : html)
      setSourceMode(true)
    }
  }

  return (
    <div className="border border-gray-200 rounded-lg overflow-hidden bg-white focus-within:ring-2 focus-within:ring-primary/30">
      <Toolbar editor={editor} sourceMode={sourceMode} onToggleSource={toggleSource} />
      {sourceMode ? (
        <textarea
          value={sourceDraft}
          onChange={e => { setSourceDraft(e.target.value); onChange(e.target.value === '<p></p>' ? '' : e.target.value) }}
          spellCheck={false}
          className="w-full font-mono text-xs leading-relaxed text-gray-700 px-4 py-3 focus:outline-none resize-y bg-gray-50/50"
          style={{ minHeight }}
          placeholder="<p>Code HTML brut…</p>"
        />
      ) : (
        <EditorContent editor={editor} />
      )}
    </div>
  )
}
