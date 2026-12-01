import { Extension, Mark, Node, mergeAttributes } from '@tiptap/core'

declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    couleurTexte: { poserCouleur: (couleur: string) => ReturnType; retirerCouleur: () => ReturnType }
    alignement: { poserAlignement: (sens: string) => ReturnType }
  }
}

/** Couleur du texte, écrite en style sur un span : le filtre d'affichage n'admet que cette propriété. */
export const CouleurTexte = Mark.create({
  name: 'couleurTexte',
  addAttributes() {
    return {
      couleur: {
        default: null,
        parseHTML: el => (el as HTMLElement).style.color || null,
        renderHTML: attrs => (attrs.couleur ? { style: `color: ${attrs.couleur}` } : {}),
      },
    }
  },
  parseHTML() {
    return [{ tag: 'span', getAttrs: el => ((el as HTMLElement).style.color ? {} : false) }]
  },
  renderHTML({ HTMLAttributes }) {
    return ['span', mergeAttributes(HTMLAttributes), 0]
  },
  addCommands() {
    return {
      poserCouleur: couleur => ({ commands }) => commands.setMark(this.name, { couleur }),
      retirerCouleur: () => ({ commands }) => commands.unsetMark(this.name),
    }
  },
})

/** Alignement des paragraphes et des titres : gauche, centré, droite, justifié. */
export const Alignement = Extension.create({
  name: 'alignement',
  addGlobalAttributes() {
    return [{
      types: ['paragraph', 'heading'],
      attributes: {
        alignement: {
          default: null,
          parseHTML: el => (el as HTMLElement).style.textAlign || null,
          renderHTML: attrs => (attrs.alignement ? { style: `text-align: ${attrs.alignement}` } : {}),
        },
      },
    }]
  },
  addCommands() {
    return {
      poserAlignement: sens => ({ commands }) =>
        ['paragraph', 'heading'].map(type => commands.updateAttributes(type, { alignement: sens })).some(Boolean),
    }
  },
})

/** Son ou vidéo hébergés par le portail, lus dans la page avec les commandes du navigateur. */
export const MediaHeberge = Node.create({
  name: 'mediaHeberge',
  group: 'block',
  atom: true,
  addAttributes() {
    return { genre: { default: 'video' }, src: { default: null } }
  },
  parseHTML() {
    return [
      { tag: 'video[src]', getAttrs: el => ({ genre: 'video', src: (el as HTMLElement).getAttribute('src') }) },
      { tag: 'audio[src]', getAttrs: el => ({ genre: 'audio', src: (el as HTMLElement).getAttribute('src') }) },
    ]
  },
  renderHTML({ node }) {
    return [node.attrs.genre === 'audio' ? 'audio' : 'video', { src: node.attrs.src, controls: 'controls', preload: 'metadata' }]
  },
})
