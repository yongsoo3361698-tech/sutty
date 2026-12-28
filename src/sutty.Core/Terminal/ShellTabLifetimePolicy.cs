using sutty.Core.Sessions;

namespace sutty.Core.Terminal;

/// <summary>One shell tab's observed lifetime; initial failures never count as an ended working session.</summary>
public sealed class ShellTabLifetimePolicy
{
    private readonly object _gate = new();
    private TerminalState _terminalState = TerminalState.Closed;
    private SessionState _sessionState = SessionState.Idle;
    private bool _terminalWasOpen;
    private bool _sessionWasConnected;
    private bool _closeRequested;
    private bool _shellExited;

    public void ObserveTerminal(TerminalState state)
    {
        lock (_gate)
        {
            // A shell that exits closes its terminal while the connection is still up. When the
            // connection is lost, the session reports that first. Local and Telnet tabs have no session.
            if (state == TerminalState.Closed && _terminalState == TerminalState.Open)
                _shellExited = _sessionState is SessionState.Idle or SessionState.Connected;
            _terminalState = state;
            if (state == TerminalState.Open)
            {
                _terminalWasOpen = true;
                _closeRequested = false;
                _shellExited = false;
            }
        }
    }

    public void ObserveSession(SessionState state)
    {
        lock (_gate)
        {
            _sessionState = state;
            if (state == SessionState.Connected)
            {
                _sessionWasConnected = true;
                _closeRequested = false;
            }
        }
    }

    public bool HasEnded
    {
        get { lock (_gate) return HasEndedCore; }
    }

    /// <summary>Mounting or focusing a retained ended tab must not silently start a second shell.</summary>
    public bool CanStartAutomatically
    {
        get { lock (_gate) return !_terminalWasOpen && _terminalState is not (TerminalState.Open or TerminalState.Opening); }
    }

    private bool HasEndedCore =>
        (_terminalWasOpen && _terminalState is TerminalState.Closed or TerminalState.Failed) ||
        (_sessionWasConnected && _sessionState is SessionState.Disconnected or SessionState.Failed);

    /// <summary>
    /// Coalesce PTY-close and transport-disconnect callbacks into one request. A tab that lost its
    /// connection or terminal stays, with its output and a way to reconnect, unless
    /// <paramref name="evenIfLost"/> is set.
    /// </summary>
    public bool TryRequestClose(bool autoCloseEnabled, bool evenIfLost = false)
    {
        lock (_gate)
        {
            if (!autoCloseEnabled || !HasEndedCore || _closeRequested) return false;
            if (!evenIfLost && !_shellExited && _sessionState != SessionState.Disconnected) return false;
            _closeRequested = true;
            return true;
        }
    }
}
