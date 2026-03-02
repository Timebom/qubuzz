// place files you want to import through the `$lib` alias in this folder.
import { env } from '$env/dynamic/public';
export const baseUrl = env.PUBLIC_API_BASE_URL || 'http://localhost:8000/api/v1'; //'/api/v1'
