import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';

import { MyGigsPage } from '../pages/MyGigsPage';

afterEach(() => vi.unstubAllGlobals());

it('empty My Gigs offers "Post a gig" and opens the post dialog', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify({ items: [], page: 1, page_size: 12, total: 0, total_pages: 1 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  );
  render(<MemoryRouter><MyGigsPage /></MemoryRouter>);

  fireEvent.click(await screen.findByRole('button', { name: 'Post a gig' }));
  expect(await screen.findByRole('dialog', { name: 'Post a gig' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Browse gigs' })).not.toBeInTheDocument();
});
