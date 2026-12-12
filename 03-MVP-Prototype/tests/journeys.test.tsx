import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../src/App';
import { StoreProvider } from '../src/state/store';
import { loadState } from '../src/lib/storage';
import { readEvents } from '../src/lib/analytics';

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <StoreProvider><App /></StoreProvider>
    </MemoryRouter>,
  );
}

async function pickFirstSlot(user: ReturnType<typeof userEvent.setup>) {
  const date = within(screen.getByRole('radiogroup', { name: 'Date' })).getAllByRole('radio').find((b) => !(b as HTMLButtonElement).disabled)!;
  await user.click(date);
  await user.click(within(screen.getByRole('radiogroup', { name: 'Time' })).getAllByRole('radio')[0]!);
}

beforeEach(() => {
  window.scrollTo = () => {};
  Element.prototype.scrollIntoView = () => {};
  // No AI server: every request fails, so the catalogue fallback is used.
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
});
afterEach(() => vi.unstubAllGlobals());

it('Journey A: trusted professional → slot → confirm → booking history, persisted', async () => {
  const user = userEvent.setup();
  const { unmount } = renderApp();
  await user.click(screen.getByRole('button', { name: 'Book again with Sunita Devi' }));
  expect(screen.getByLabelText(/Notes for Sunita/)).toHaveValue('2 bathrooms. Hard-water stains on the shower glass.');
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
  expect(await screen.findByText('Booking confirmed')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'View my bookings' }));
  expect(screen.getByText('Bathroom Deep Cleaning')).toBeInTheDocument();

  // "Refresh": a new app instance reads the same storage.
  unmount();
  expect(loadState().bookings.filter((b) => b.status === 'upcoming')).toHaveLength(1);
  const names = readEvents().map((e) => e.name);
  expect(names).toEqual(expect.arrayContaining(['home_viewed', 'rebooking_started', 'previous_professional_selected', 'slot_selected', 'booking_confirmed', 'rebooking_completed']));
});

it('Journey A: an unavailable preferred professional is never silently replaced', async () => {
  const user = userEvent.setup();
  renderApp();
  await user.click(screen.getByRole('button', { name: 'Book again with Ramesh Kumar' }));
  expect(screen.getByText(/isn’t available this week/)).toBeInTheDocument();
  expect(screen.getByText('Ramesh Kumar')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Notify me when available' }));
  expect(screen.getByRole('button', { name: /We’ll notify you/ })).toBeDisabled();
  expect(readEvents().map((e) => e.name)).toEqual(expect.arrayContaining(['preferred_professional_unavailable', 'availability_notification_requested']));
});

it('Journey B: describe issues → confirm only selected services → book each → history', async () => {
  const user = userEvent.setup();
  renderApp();
  await user.type(screen.getByLabelText('Describe what needs attention at home'), 'AC not cooling, kitchen tap leaking and sofa needs cleaning');
  await user.click(screen.getByRole('button', { name: 'Find services' }));
  expect(await screen.findByText('Catalogue match (offline mode)')).toBeInTheDocument();
  const list = screen.getByRole('list', { name: 'Recommended services' });
  expect(within(list).getAllByRole('checkbox')).toHaveLength(3);

  // Recommendation confirmation: untick one, remove one, continue with the rest.
  await user.click(screen.getByRole('checkbox', { name: 'Include Sofa Cleaning' }));
  const tapCard = screen.getByText('Tap & Leak Repair').closest('li')!;
  await user.click(within(tapCard).getByRole('button', { name: /Remove/ }));
  await user.click(screen.getByRole('button', { name: 'Continue with 1 service' }));

  expect(loadState().cart!.items.map((i) => i.serviceId)).toEqual(['ac-repair']);
  await user.click(screen.getByRole('link', { name: /Choose a professional/ }));
  await user.click(screen.getByRole('button', { name: 'Choose Vikram Shetty' }));
  await pickFirstSlot(user);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
  expect(await screen.findByText('Booking confirmed')).toBeInTheDocument();

  const ai = loadState().bookings.filter((b) => b.source === 'ai');
  expect(ai.map((b) => b.serviceId)).toEqual(['ac-repair']);
  const names = readEvents().map((e) => e.name);
  expect(names).toEqual(expect.arrayContaining(['household_issues_submitted', 'services_recommended', 'recommendation_removed', 'recommendation_accepted', 'multi_service_booking_started', 'alternative_professional_selected', 'booking_confirmed']));
  expect(names.filter((n) => n === 'recommendation_accepted')).toHaveLength(1);
});
