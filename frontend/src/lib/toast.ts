export type ToastTone = 'success' | 'error' | 'info';
export function notify(message: string, tone: ToastTone = 'info') {
  window.dispatchEvent(new CustomEvent('app:toast', { detail: { message, tone } }));
}
