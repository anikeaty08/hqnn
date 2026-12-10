import { NextResponse } from 'next/server';

export async function GET() {
  return NextResponse.json(
    {
      status: 'healthy',
      service: 'valence-q-frontend',
      region: process.env.AWS_REGION || 'us-east-1',
      deployment: 'aws-amplify-ecs-compatible',
      timestamp: new Date().toISOString(),
      models: {
        hqnn_circuit: '8-qubit-2-layer',
        backend_api: 'fastapi-ecs-fargate',
        batch_compute: 'aws-batch-spot',
      },
    },
    { status: 200 }
  );
}
