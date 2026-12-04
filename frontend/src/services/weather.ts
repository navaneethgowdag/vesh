import { api } from './api';
import { Weather } from '../types';

/**
 * Service for retrieving live weather and real-time city search.
 */
export const weatherService = {
  async getWeather(city?: string, latitude?: number, longitude?: number): Promise<Weather> {
    return api.weather.getCurrent(city, latitude, longitude);
  },

  async searchCities(query: string, limit: number = 6) {
    return api.weather.searchCities(query, limit);
  },
};
