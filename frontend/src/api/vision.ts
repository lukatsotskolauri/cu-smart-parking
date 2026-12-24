import { useBookingChange, type Booking } from './bookings';
import { apiGetBlob, apiPost, type Explanation } from './client';

export type PlateMethod = 'easyocr' | 'cnn' | 'mock';

export interface PlateResult {
  plate: string | null;
  confidence: number;
  method: PlateMethod;
  /** mock: no real reader could read the plate. */
  simulated: boolean;
  raw_text: string;
  /** Shares of the photo's width and height. */
  region: { x: number; y: number; width: number; height: number } | null;
  status: 'checked_in' | 'no_booking' | 'unreadable' | 'check_in_failed' | 'not_asked';
  booking: Booking | null;
  error_key: string | null;
  error_params: Record<string, unknown>;
  explanation: Explanation;
}

/** Reads the plate and checks in the booking of the car: a change to bookings like any other. */
export const useRecognizePlate = () =>
  useBookingChange((photo: Blob) => {
    const form = new FormData();
    form.append('image', photo, 'car.jpg');
    return apiPost<PlateResult>('/vision/recognize-plate', form);
  });

/** A synthetic photo of the driver's own plate, for trying it out (simulated). */
export const fetchSamplePlate = () => apiGetBlob('/vision/sample-plate');
