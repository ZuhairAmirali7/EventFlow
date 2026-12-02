import { screen } from '@testing-library/react';
import { Ticket } from '@/components/Ticket';
import { Perforation } from '@/components/Perforation';
import { renderApp } from './helpers';

describe('Ticket', () => {
  it('shows event facts, the serial and stub content', () => {
    renderApp(<Ticket title="Neon Nights Festival" startsAt="2030-12-12T15:00:00Z" venue="Expo Hall A" city="Lahore" serial="EF-7KQ2ZP"
      lines={[{ label: '2 × General Admission', value: '$50.00' }]} stub={<p>stub content</p>} />);
    expect(screen.getByRole('heading', { name: 'Neon Nights Festival' })).toBeInTheDocument();
    expect(screen.getByText(/Expo Hall A · Lahore/)).toBeInTheDocument();
    expect(screen.getByTestId('reference')).toHaveTextContent('EF-7KQ2ZP');
    expect(screen.getByText('stub content')).toBeInTheDocument();
  });
  it('perforation is decorative and has both orientations', () => {
    const { container } = renderApp(<><Perforation /><Perforation orientation="vertical" /></>);
    expect(container.querySelector('[data-perforation="horizontal"]')).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelector('[data-perforation="vertical"]')).toBeInTheDocument();
  });
});
