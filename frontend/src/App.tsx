import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router-dom';
import { Layout } from '@/components/layout/Layout';
import { OrganizerShell } from '@/components/layout/OrganizerShell';
import { RequireRole } from '@/lib/auth';
import { Skeleton } from '@/components/ui/Feedback';

const Home = lazy(() => import('@/pages/Home'));
const EventDetail = lazy(() => import('@/pages/EventDetail'));
const Checkout = lazy(() => import('@/pages/Checkout'));
const BookingPage = lazy(() => import('@/pages/BookingPage'));
const MyBookings = lazy(() => import('@/pages/MyBookings'));
const MyFiles = lazy(() => import('@/pages/MyFiles'));
const Login = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Login })));
const Register = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Register })));
const Dashboard = lazy(() => import('@/pages/organizer/Dashboard'));
const OrganizerEvents = lazy(() => import('@/pages/organizer/Events'));
const EventEditor = lazy(() => import('@/pages/organizer/EventEditor'));
const OrganizerBookings = lazy(() => import('@/pages/organizer/Bookings'));
const CheckIn = lazy(() => import('@/pages/organizer/CheckIn'));
const Activity = lazy(() => import('@/pages/organizer/Activity'));
const Operations = lazy(() => import('@/pages/admin/Operations'));
const NotFound = lazy(() => import('@/pages/NotFound'));

const fallback = (
  <div className="container-page py-10" role="status" aria-label="Loading"><Skeleton className="h-8 w-64" /><Skeleton className="mt-6 h-64 w-full" /></div>
);
const ORG = ['organizer', 'admin'] as ('organizer' | 'admin')[];

export default function App() {
  return (
    <Suspense fallback={fallback}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="events/:idOrSlug" element={<EventDetail />} />
          <Route path="login" element={<Login />} />
          <Route path="register" element={<Register />} />
          <Route path="checkout" element={<RequireRole><Checkout /></RequireRole>} />
          <Route path="bookings/:reference" element={<RequireRole><BookingPage /></RequireRole>} />
          <Route path="me/bookings" element={<RequireRole><MyBookings /></RequireRole>} />
          <Route path="me/files" element={<RequireRole><MyFiles /></RequireRole>} />
          <Route path="organizer" element={<RequireRole roles={ORG}><OrganizerShell /></RequireRole>}>
            <Route index element={<Dashboard />} />
            <Route path="events" element={<OrganizerEvents />} />
            <Route path="events/new" element={<EventEditor />} />
            <Route path="events/:id/edit" element={<EventEditor />} />
            <Route path="bookings" element={<OrganizerBookings />} />
            <Route path="check-in" element={<CheckIn />} />
            <Route path="activity" element={<Activity />} />
          </Route>
          <Route path="admin/operations" element={<RequireRole roles={['admin']}><Operations /></RequireRole>} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
