import socket
import threading
import queue

from buildMessage_2 import build_handshake_message, recvExact
from parseMessage_2 import parse_handshake_message, recv_full_message, parse_message

class Server:
    def __init__(self, host, port: int, msgQueue: queue.Queue, peer_id, connections):
        self.host = host
        self.port = int(port)
        self.peer_id = int(peer_id)
        self.servSocket = None
        self.running = False
        self.thread = None

        # queue for passing msgs to peerProcess
        self.msgQueue = msgQueue
        
        # shared connection map from peer ID to socket
        self.connections = connections

    # starts the server thread to listen for incoming connections in the background
    def start(self):
        if self.running:
            return
        self.running = True

        # run listener in daemon thread as to not block the main thread
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()

        # MAIN LOOP: listen for incoming connections and handle them in separate threads
    def listen(self):
        self.servSocket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        
        # allows restart of server w/o errors
        self.servSocket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        self.servSocket.bind((self.host, self.port))
        self.servSocket.listen()

        # print to show its working
        print(f"Peer {self.peer_id} is listening on {self.host}:{self.port}")

        # accept incoming connections and handle them in separate threads, until the server is stopped
        while self.running:
            try:
                clientSocket, addr = self.servSocket.accept()
                threading.Thread(target=self.handlePeer, args=(clientSocket, addr), daemon=True).start()
            except Exception as e:
                if self.running:
                    print(f"error with listening {e}")

    # handles a single peer connection
    def handlePeer(self, clientSocket, addr):
        remotePeerID = None
        try:
            # perform handshake logic
            handshake = recvExact(clientSocket, 32)

            # ensure full handshake
            while len(handshake) < 32:
                more = clientSocket.recv(32 - len(handshake))
                if not more:
                    raise ConnectionError("socket closed during handshake")
                handshake += more

            # validate format and get peer ID
            _, _, remotePeerID = parse_handshake_message(handshake)

            # send handshake response back to the peer
            clientSocket.sendall(build_handshake_message(self.peer_id))

            # store the connection to send msgs later
            self.connections[remotePeerID] = clientSocket
            
            # notify peerProcess of new connection
            self.msgQueue.put(("connected to peer", remotePeerID, addr))
            
            #end handshake logic

            # listen for messages until connection is closed
            while self.running:
                # read 1 full msg
                fullMsg = recv_full_message(clientSocket)

                # decode msg and pass to peerProcess
                msgType, payload = parse_message(fullMsg)
                self.msgQueue.put((f"received message of type {msgType} from peer", remotePeerID, payload))

        except Exception as e:
            # handling disconnect & other errors
            if remotePeerID is not None:
                print(f"connection to peer {remotePeerID} lost: {e}")
            else:
                self.msgQueue.put(("connection from unknown peer lost", str(addr), str(e)))
        finally:
            # clean up connection
            if remotePeerID in self.connections:
                del self.connections[remotePeerID]
            try:
                clientSocket.close()
            except Exception as e:
                pass

    # stops the server and closes the socket safely
    def stop(self):
        self.running = False
        if self.servSocket:
            try:
                self.servSocket.close()
            except Exception as e:
                pass