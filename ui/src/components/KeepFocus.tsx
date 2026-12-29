import { Component, type ReactNode } from "react";

/**
 * Quand un écran en remplace un autre, rend le focus au bouton de même identifiant
 * (« Ouvrir… », « Arrêter », « Pause »…). React n'a pas d'équivalent en hook de getSnapshotBeforeUpdate.
 */
export class KeepFocus extends Component<{ children: ReactNode }> {
  override getSnapshotBeforeUpdate(): string {
    return document.activeElement?.id ?? "";
  }

  override componentDidUpdate(_props: unknown, _state: unknown, id: string): void {
    if (id && document.activeElement?.id !== id) document.getElementById(id)?.focus({ preventScroll: true });
  }

  override render() {
    return this.props.children;
  }
}
