import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import type { ProcurementRequest } from '@/types/database';

export const approvalStatusDisplay = {
  pending: { label: 'Pending', color: 'bg-amber-100 text-amber-800' },
  approved: { label: 'Approved', color: 'bg-green-100 text-green-800' },
  rejected: { label: 'Rejected', color: 'bg-red-100 text-red-700' },
  not_required: { label: 'Approval not required', color: 'bg-ink-800/[0.08] text-ink/70' },
} satisfies Record<ProcurementRequest['approval_status'], { label: string; color: string }>;

/**
 * Merge Tailwind CSS classes with clsx
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Format currency value
 */
export function formatCurrency(value: number, currency: string = 'USD'): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
  }).format(value);
}

/**
 * Format date
 */
export function formatDate(date: string | Date): string {
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date(date));
}

/**
 * Format date and time
 */
export function formatDateTime(date: string | Date): string {
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(date));
}

/**
 * Get status badge color
 */
export function getStatusColor(status: 'open' | 'in_progress' | 'closed'): string {
  const colors = {
    open: 'bg-green-100 text-green-800',
    in_progress: 'bg-amber-100 text-amber-800',
    closed: 'bg-ink-800/[0.06] text-ink/70',
  };
  return colors[status] || colors.open;
}

/**
 * Get status label
 */
export function getStatusLabel(status: 'open' | 'in_progress' | 'closed'): string {
  const labels = {
    open: 'Open',
    in_progress: 'In Progress',
    closed: 'Closed',
  };
  return labels[status] || status;
}
