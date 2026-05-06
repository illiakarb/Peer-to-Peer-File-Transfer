import socket
import threading

from buildMessage_2 import build_handshake_message, recvExact
from parseMessage_2 import parse_handshake_message, recv_full_message, parse_message


class Client:
    def __init__(self, peer_id, msgQueue, connections):
        self.peer_id = int(peer_id)
        self.msgQueue = msgQueue
        self.connections = connections

    # connects to a peer at the given host and port, performs handshake, and starts listening for messages from that peer
    def connectToPeer(self, host, port, expectedPeerID):
        expectedPeerID = int(expectedPeerID)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, int(port)))

        # perform handshake by sending handshake message with own peer ID
        handshakeMsg = build_handshake_message(self.peer_id)
        sock.sendall(handshakeMsg)

        # wait for handshake response and verify peer ID
        resp = recvExact(sock, 32)
        while len(resp) < 32:
            more = sock.recv(32 - len(resp))
            if not more:
                raise ConnectionError("socket closed during handshake")
            resp += more
        _, _, remotePeerID = parse_handshake_message(resp)

        if remotePeerID != expectedPeerID:
            sock.close()
            raise ValueError(f"Expected peer ID {expectedPeerID} but got {remotePeerID}")
        
        self.connections[remotePeerID] = sock
        self.msgQueue.put((f"connected to peer", remotePeerID, (host, port)))

        threading.Thread(target=self.listenToPeer, args=(sock, remotePeerID), daemon=True).start()
        return sock

    # listens for messages from a connected peer until the connection is closed, then removes the peer from the connections dict
    def listenToPeer(self, socket, remotePeerID):
        try:
            while True:
                fullMsg = recv_full_message(socket)
                msgType, payload = parse_message(fullMsg)
                self.msgQueue.put((f"received message of type {msgType} from peer", remotePeerID, msgType, payload))
        # error case
        except Exception as e:
            self.msgQueue.put(("connection to peer lost", remotePeerID, str(e)))
        finally:
            # remove from connections dict and close socket
            if remotePeerID in self.connections:
                del self.connections[remotePeerID]
            try:
                socket.close()
            except Exception:
                pass