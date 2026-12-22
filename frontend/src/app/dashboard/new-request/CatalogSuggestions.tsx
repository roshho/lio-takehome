'use client';

import { useEffect, useState } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';
import * as api from '@/lib/api';
import { formatCurrency } from '@/lib/utils';

const PAGE_SIZE = 5;

/**
 * Negotiated catalog articles matching an order line's description. Reference only:
 * the requester edits the line's own price. Results refresh as the text settles.
 */
export function CatalogSuggestions({ description, vendor }: { description: string; vendor: string }) {
  const [text, setText] = useState(description.trim());
  useEffect(() => {
    const timer = setTimeout(() => setText(description.trim()), 300);
    return () => clearTimeout(timer);
  }, [description]);

  const query = useInfiniteQuery({
    queryKey: ['article-suggestions', text, vendor.trim()],
    queryFn: ({ pageParam }) =>
      api.articles.list({ suggest: text, vendor: vendor.trim() || undefined, limit: PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) => {
      const next = last.offset + last.items.length;
      return next < last.total ? next : undefined;
    },
    enabled: text.length >= 2,
  });

  if (text.length < 2 || query.isError) return null;
  const pages = query.data?.pages ?? [];
  const items = pages.flatMap((page) => page.items);
  const total = pages[0]?.total ?? 0;
  if (query.isPending) return <p className="mt-3 text-xs text-gray-500">Searching catalog…</p>;
  if (total === 0) return <p className="mt-3 text-xs text-gray-500">No catalog matches.</p>;

  return (
    <div className="mt-3 rounded-md bg-gray-50 p-3" role="region" aria-label="Catalog suggestions">
      <p className="mb-2 text-xs font-medium text-gray-600">
        {total} catalog {total === 1 ? 'match' : 'matches'} with negotiated prices
        {pages[0]?.limited && ' (word matches only; semantic search is unavailable)'}
      </p>
      <ul className="divide-y divide-gray-200">
        {items.map((article) => (
          <li key={article.id} className="flex items-baseline justify-between gap-4 py-1.5 text-sm">
            <span>
              <span className="font-mono text-xs text-gray-500">{article.article_number}</span>{' '}
              <span className="text-ink">{article.description}</span>
              <span className="text-gray-500"> · {article.supplier_name}</span>
            </span>
            <span className="whitespace-nowrap font-medium text-ink">
              {formatCurrency(Number(article.unit_price), article.currency)} / {article.unit}
            </span>
          </li>
        ))}
      </ul>
      {query.hasNextPage && (
        <button
          type="button"
          onClick={() => query.fetchNextPage()}
          disabled={query.isFetchingNextPage}
          className="mt-2 text-xs font-medium text-accent hover:underline disabled:opacity-50"
        >
          {query.isFetchingNextPage ? 'Loading…' : `Show more (${total - items.length} left)`}
        </button>
      )}
    </div>
  );
}
