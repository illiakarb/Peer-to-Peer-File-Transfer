from datetime import datetime

# LOGGING FOR PEER-TO-PEER FILE SHARING - Isaac Probst 4/14/2026

# Main log writer, w/ time included
def logBuilder(id, line):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    full_line = f"[{now}]: {line}\n"
    filename = f"log_peer_{id}.log"

    with open(filename, "a") as f:
        f.write(full_line)

# compatibility helper for current code
def peerLog(my_id, message_tail):
    line = f"Peer {my_id} {message_tail}."
    logBuilder(my_id, line)

# successful handshake out
def logTCPOut(my_id, other_id):
    line = f"Peer {my_id} makes a connection to Peer {other_id}."
    logBuilder(my_id, line)

# successful handshake in
def logTCPIn(my_id, other_id):
    line = f"Peer {my_id} is connected from Peer {other_id}."
    logBuilder(my_id, line)

# new preferred neighbors logged
def logPreferredNeighbors(my_id, neighbor_list):
    ids_str = ",".join(str(n) for n in neighbor_list)
    line = f"Peer {my_id} has the preferred neighbors {ids_str}."
    logBuilder(my_id, line)

# new neighbor optimistically unchoked
def logOptUnchoked(my_id, other_id):
    line = f"Peer {my_id} has the optimistically unchoked neighbor {other_id}."
    logBuilder(my_id, line)

# peer received UNCHOKE from another peer
def logUnchoked(my_id, other_id):
    line = f"Peer {my_id} is unchoked by {other_id}."
    logBuilder(my_id, line)

# peer received CHOKE from another peer
def logChoked(my_id, other_id):
    line = f"Peer {my_id} is choked by {other_id}."
    logBuilder(my_id, line)

# peer received have
def logReceivedHave(my_id, other_id, piece_idx):
    line = f"Peer {my_id} received the 'have' message from {other_id} for the piece {piece_idx}."
    logBuilder(my_id, line)

# peer received interested
def logRcvInterested(my_id, other_id):
    line = f"Peer {my_id} received the 'interested' message from {other_id}."
    logBuilder(my_id, line)

# peer received not interested
def logRcvNotInterested(my_id, other_id):
    line = f"Peer {my_id} received the 'not interested' message from {other_id}."
    logBuilder(my_id, line)

# piece downloaded, print with total
def logPieceDownloaded(my_id, other_id, piece_idx, total_pieces):
    line = f"Peer {my_id} has downloaded the piece {piece_idx} from {other_id}. Now the number of pieces it has is {total_pieces}."
    logBuilder(my_id, line)

# peer has entire file
def logDownloadComplete(my_id):
    line = f"Peer {my_id} has downloaded the complete file."
    logBuilder(my_id, line)