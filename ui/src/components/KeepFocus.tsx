import { Component, type ReactNode } from "react";

/**
 * When one screen replaces another, give focus back to the button with the same id
 * (open, stop, pause…). React has no hook equivalent of getSnapshotBeforeUpdate.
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
