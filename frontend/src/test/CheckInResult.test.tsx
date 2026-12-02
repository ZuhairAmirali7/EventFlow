import { render, screen } from '@testing-library/react';
import { CheckInResultCard, outcomeFromError } from '@/components/CheckInResult';
import { ApiError } from '@/lib/api';
import { sampleBooking } from './helpers';

describe('check-in result states', () => {
  it('success', () => {
    render(<CheckInResultCard outcome={{ kind: 'checked_in', booking: sampleBooking() }} />);
    expect(screen.getByText('Checked in')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveAttribute('data-result', 'checked_in');
    expect(screen.getByText('EF-7KQ2ZP')).toBeInTheDocument();
  });
  it('already checked in shows the time', () => {
    render(<CheckInResultCard outcome={outcomeFromError(new ApiError(409, 'ALREADY_CHECKED_IN', 'x', { checked_in_at: '2030-12-12T15:30:00Z' }))} />);
    expect(screen.getByText('Already checked in')).toBeInTheDocument();
    expect(screen.getByText(/This ticket was used at/)).toBeInTheDocument();
  });
  it('invalid (404)', () => {
    render(<CheckInResultCard outcome={outcomeFromError(new ApiError(404, 'NOT_FOUND', 'x'))} />);
    expect(screen.getByText('Invalid ticket')).toBeInTheDocument();
  });
  it('wrong event (403)', () => {
    render(<CheckInResultCard outcome={outcomeFromError(new ApiError(403, 'FORBIDDEN', 'x'))} />);
    expect(screen.getByText('Wrong event')).toBeInTheDocument();
  });
  it('cancelled (409 INVALID_STATE)', () => {
    render(<CheckInResultCard outcome={outcomeFromError(new ApiError(409, 'INVALID_STATE', 'x'))} />);
    expect(screen.getByText('Booking cancelled')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveAttribute('data-result', 'cancelled');
  });
});
