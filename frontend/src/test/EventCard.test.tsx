import { screen } from '@testing-library/react';
import { EventCard } from '@/components/events/EventCard';
import { renderApp, sampleEvent } from './helpers';

describe('EventCard', () => {
  it('shows title, venue, price and remaining count', () => {
    renderApp(<EventCard event={sampleEvent()} />);
    expect(screen.getByRole('link', { name: 'Neon Nights Festival' })).toHaveAttribute('href', '/events/neon-nights');
    expect(screen.getByText(/Expo Hall A · Lahore/)).toBeInTheDocument();
    expect(screen.getByText(/from \$25/)).toBeInTheDocument();
    expect(screen.getByText('180 left')).toBeInTheDocument();
  });
  it('flags low availability with the warning tone', () => {
    renderApp(<EventCard event={sampleEvent({ remaining: 7 })} />);
    expect(screen.getByText('7 left')).toHaveClass('text-warning');
  });
  it('shows "Sold out"', () => {
    renderApp(<EventCard event={sampleEvent({ remaining: 0 })} />);
    expect(screen.getByText('Sold out')).toHaveClass('text-negative');
  });
  it('uses the fallback image when image_url is missing', () => {
    const { container } = renderApp(<EventCard event={sampleEvent({ image_url: null })} />);
    expect(container.querySelector('img')).toHaveAttribute('src', '/images/events/fallback.svg');
  });
});
