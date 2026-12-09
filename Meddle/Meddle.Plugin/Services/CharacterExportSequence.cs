using System.Collections.Concurrent;

namespace Meddle.Plugin.Services;

/// <summary>
/// Uses the same gate as icon extraction, manual batches and Blender requests.
/// Only the framework thread consumes finished rigs and reads the game sheets.
/// </summary>
internal sealed class CharacterExportSequence(SemaphoreSlim operationGate)
{
    private readonly ConcurrentQueue<(ushort Race, string? Face)> completed = new();

    public Task Current { get; private set; } = Task.CompletedTask;

    public Task Start(Func<bool> export, ushort race, string? face, CancellationToken token)
    {
        if (!Current.IsCompleted)
            throw new InvalidOperationException("A character export is already running.");

        Current = Task.Run(async () =>
        {
            await operationGate.WaitAsync(token).ConfigureAwait(false);
            try
            {
                token.ThrowIfCancellationRequested();
                if (export() && !token.IsCancellationRequested)
                    completed.Enqueue((race, face));
            }
            finally
            {
                operationGate.Release();
            }
        }, token);
        return Current;
    }

    public bool TryTakeCompletedRig(out (ushort Race, string? Face) rig) => completed.TryDequeue(out rig);
}
