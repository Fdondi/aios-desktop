import { isValidElement, type ReactNode } from 'react'

/** A cell that is only a figure ("€184,200", "96%", "-3.5"): it lines up on the right of its
 * column in a document. The Word builder uses the same rule (office/word.py). */
export const isFigure = (text: string): boolean => /^[€$£¥+\-−(]*\s?\d[\d.,\s]*[%€$£¥)]*$/.test(text.trim())

/** The words of rendered Markdown, without its marks. */
export function plainText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(plainText).join('')
  if (isValidElement<{ children?: ReactNode }>(node)) return plainText(node.props.children)
  return ''
}
