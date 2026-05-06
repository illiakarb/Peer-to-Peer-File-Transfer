import sys
import queue
import math
import os
import random

from parseConfig_1 import parse_common_config, parse_peerinfo
from log_2 import peerLog
from server_4 import Server
from client_4 import Client
from manageChoke_3 import ChokeManager
from fileStates_2 import FileStates
from buildMessage_2 import build_bitfield, build_have, build_interested, build_not_interested, build_request, build_piece
from processFile_3 import read_piece, write_piece


# send raw bytes to one connected peer
def send_raw_message(peer_id, data, connections):
    peer_id = int(peer_id)

    if peer_id not in connections:
        print(f"cannot send message to peer {peer_id}, not connected")
        return

    try:
        connections[peer_id].sendall(data)
    except Exception as e:
        print(f"error sending message to peer {peer_id}: {e}")


def bitfield_bytes_to_list(bitfield_bytes, num_pieces):
    output = [0] * num_pieces

    piece_index = 0
    while piece_index < num_pieces:
        byte_index = piece_index // 8
        bit_index = 7 - (piece_index % 8)

        if byte_index < len(bitfield_bytes):
            if bitfield_bytes[byte_index] & (1 << bit_index):
                output[piece_index] = 1

        piece_index = piece_index + 1

    return output

def count_pieces(file_state):
    total = 0
    i = 0
    while i < file_state.numPieces:
        if file_state.bitfield[i] == 1:
            total = total + 1
        i = i + 1
    return total

def ensure_local_file(peer_id, common_cfg, has_file):
    folder = f"peer_{peer_id}"
    path = os.path.join(folder, common_cfg["FileName"])
    file_size = int(common_cfg["FileSize"])
    os.makedirs(folder, exist_ok=True)

    if not has_file:
        if not os.path.exists(path):
            file = open(path, "wb")
            file.truncate(file_size)
            file.close()

def send_bitfield_to_peer(remote_peer_id, file_state, connections):
    bitfield_bytes = file_state.getBitfieldBytes()
    message = build_bitfield(bitfield_bytes)
    send_raw_message(remote_peer_id, message, connections)


def update_interest_to_peer(remote_peer_id, file_state, connections):
    interesting_pieces = file_state.getRequestedPieces(remote_peer_id)

    if len(interesting_pieces) > 0:
        send_raw_message(remote_peer_id, build_interested(), connections)
    else:
        send_raw_message(remote_peer_id, build_not_interested(), connections)

def request_one_piece_from_peer(my_peer_id, remote_peer_id, file_state, connections, choked_by_neighbors, outstanding_requests):
    remote_peer_id = int(remote_peer_id)
    if remote_peer_id in choked_by_neighbors:
        return

    interesting_pieces = file_state.getRequestedPieces(remote_peer_id)
    if len(interesting_pieces) == 0:
        send_raw_message(remote_peer_id, build_not_interested(), connections)
        return

    piece_index = random.choice(interesting_pieces)
    file_state.markRequested(piece_index)
    outstanding_requests[remote_peer_id] = piece_index
    send_raw_message(remote_peer_id, build_request(piece_index), connections)
    print(f"Peer {my_peer_id} requested piece {piece_index} from peer {remote_peer_id}")

def send_have_to_all(piece_index, connections):
    message = build_have(piece_index)
    for remote_peer_id in list(connections.keys()):
        send_raw_message(remote_peer_id, message, connections)

def all_peers_complete(my_peer_id, peer_info_cfg, file_state):
    if not file_state.is_complete():
        return False
    for peer in peer_info_cfg:
        remote_peer_id = int(peer['peer_id'])

        if remote_peer_id == int(my_peer_id):
            continue

        if remote_peer_id not in file_state.neighborBitfields:
            return False

        neighbor_bits = file_state.neighborBitfields[remote_peer_id]
        i = 0
        while i < len(neighbor_bits):
            if neighbor_bits[i] != 1:
                return False
            i = i + 1

    return True

# handle queue events that are not actual protocol data
def handle_system_event(my_peer_id, event, file_state, connections, prev_peer_ids, bitfield_sent):
    # client/server event format:
    # ("connected to peer", remotePeerID, (host, port))
    if len(event) == 3 and event[0] == "connected to peer":
        remote_peer_id = int(event[1])

        if remote_peer_id in prev_peer_ids:
            peerLog(my_peer_id, f"makes a connection to Peer [{remote_peer_id}]")
        else:
            peerLog(my_peer_id, f"is connected from Peer [{remote_peer_id}]")

        print(f"Peer {my_peer_id} connected to peer {remote_peer_id}")

        if remote_peer_id not in bitfield_sent:
            send_bitfield_to_peer(remote_peer_id, file_state, connections)
            bitfield_sent.add(remote_peer_id)
        return

    if len(event) >= 1 and event[0] == "connection to peer lost":
        print(f"Peer {my_peer_id} lost connection to peer {event[1]}: {event[2]}")
        return

    if len(event) >= 1 and event[0] == "connection from unknown peer lost":
        print(f"Peer {my_peer_id} got unknown disconnect event: {event}")
        return

    print(f"Peer {my_peer_id} got unknown system event: {event}")


# handle choke message
def handle_choke_message(my_peer_id, remote_peer_id, choked_by_neighbors, file_state, outstanding_requests):
    remote_peer_id = int(remote_peer_id)
    choked_by_neighbors.add(remote_peer_id)

    if remote_peer_id in outstanding_requests:
        piece_index = outstanding_requests[remote_peer_id]
        file_state.requestedPieces.discard(piece_index)
        del outstanding_requests[remote_peer_id]

    peerLog(my_peer_id, f"is choked by [{remote_peer_id}]")
    print(f"Peer {my_peer_id} was choked by peer {remote_peer_id}")


# handle unchoke message
def handle_unchoke_message(my_peer_id, remote_peer_id, file_state, connections, choked_by_neighbors, outstanding_requests):
    remote_peer_id = int(remote_peer_id)
    if remote_peer_id in choked_by_neighbors:
        choked_by_neighbors.remove(remote_peer_id)

    peerLog(my_peer_id, f"is unchoked by [{remote_peer_id}]")
    print(f"Peer {my_peer_id} was unchoked by peer {remote_peer_id}")
    request_one_piece_from_peer(my_peer_id, remote_peer_id, file_state, connections, choked_by_neighbors, outstanding_requests)


# handle interested message
def handle_interested_message(my_peer_id, remote_peer_id, choke_manager):
    choke_manager.mark_interested(remote_peer_id)
    choke_manager.recalculate_preferred_neighbors()
    choke_manager.recalculate_optimistic_unchoked_neighbor()

    peerLog(my_peer_id, f"received the 'interested' message from [{remote_peer_id}]")
    print(f"Peer {my_peer_id} received interested from peer {remote_peer_id}")


# handle not interested message
def handle_not_interested_message(my_peer_id, remote_peer_id, choke_manager):
    choke_manager.mark_not_interested(remote_peer_id)
    choke_manager.recalculate_preferred_neighbors()
    choke_manager.recalculate_optimistic_unchoked_neighbor()

    peerLog(my_peer_id, f"received the 'not interested' message from [{remote_peer_id}]")
    print(f"Peer {my_peer_id} received not interested from peer {remote_peer_id}")


# handle have message
def handle_have_message(my_peer_id, remote_peer_id, payload, file_state, connections):
    if len(payload) < 4:
        print(f"Peer {my_peer_id} got bad HAVE payload from peer {remote_peer_id}")
        return

    piece_index = int.from_bytes(payload[:4], byteorder='big')
    file_state.updateNeighborPiece(remote_peer_id, piece_index)

    peerLog(my_peer_id, f"received the 'have' message from [{remote_peer_id}] for the piece [{piece_index}]")
    print(f"Peer {my_peer_id} received have from peer {remote_peer_id} for piece {piece_index}")
    update_interest_to_peer(remote_peer_id, file_state, connections)


# handle bitfield message
def handle_bitfield_message(my_peer_id, remote_peer_id, payload, file_state, connections):
    neighbor_bits = bitfield_bytes_to_list(payload, file_state.numPieces)
    file_state.setNeighborBitfield(remote_peer_id, neighbor_bits)

    print(f"Peer {my_peer_id} received bitfield from peer {remote_peer_id} with {len(payload)} bytes")
    update_interest_to_peer(remote_peer_id, file_state, connections)


# handle request message
def handle_request_message(my_peer_id, remote_peer_id, payload, file_state, choke_manager, connections, common_cfg):
    if len(payload) < 4:
        print(f"Peer {my_peer_id} got bad REQUEST payload from peer {remote_peer_id}")
        return

    piece_index = int.from_bytes(payload[:4], byteorder='big')
    print(f"Peer {my_peer_id} received request from peer {remote_peer_id} for piece {piece_index}")

    if choke_manager.is_choking_neighbor(remote_peer_id):
        return
    if not file_state.hasPiece(piece_index):
        return

    try:
        piece_data = read_piece(piece_index, int(common_cfg["PieceSize"]), common_cfg["FileName"], my_peer_id)
        send_raw_message(remote_peer_id, build_piece(piece_index, piece_data), connections)
    except Exception as e:
        print(f"Peer {my_peer_id} could not read piece {piece_index}: {e}")

# handle piece message
def handle_piece_message(my_peer_id, remote_peer_id, payload, choke_manager, file_state, connections, common_cfg, outstanding_requests, choked_by_neighbors):
    if len(payload) < 4:
        print(f"Peer {my_peer_id} got bad PIECE payload from peer {remote_peer_id}")
        return

    piece_index = int.from_bytes(payload[:4], byteorder='big')
    piece_data = payload[4:]

    choke_manager.record_download(remote_peer_id, len(piece_data))
    if not file_state.hasPiece(piece_index):
        try:
            write_piece(piece_index, piece_data, int(common_cfg["PieceSize"]), common_cfg["FileName"], my_peer_id)
            file_state.addPiece(piece_index)
            if remote_peer_id in outstanding_requests:
                if outstanding_requests[remote_peer_id] == piece_index:
                    del outstanding_requests[remote_peer_id]

            piece_count = count_pieces(file_state)
            peerLog(my_peer_id, f"has downloaded the piece [{piece_index}] from [{remote_peer_id}]. Now the number of pieces it has is [{piece_count}]")

            print(f"Peer {my_peer_id} received piece {piece_index} from peer {remote_peer_id} with {len(piece_data)} bytes")
            send_have_to_all(piece_index, connections)

            for other_peer_id in list(connections.keys()):
                if other_peer_id != my_peer_id:
                    update_interest_to_peer(other_peer_id, file_state, connections)

            if file_state.is_complete():
                choke_manager.set_has_complete_file(True)
                peerLog(my_peer_id, "has downloaded the complete file")

            request_one_piece_from_peer(my_peer_id, remote_peer_id, file_state, connections, choked_by_neighbors, outstanding_requests)

        except Exception as e:
            print(f"Peer {my_peer_id} could not save piece {piece_index}: {e}")


# handle one parsed protocol message
def handle_protocol_message(my_peer_id, remote_peer_id, message_type, payload, choke_manager, file_state, connections, common_cfg, choked_by_neighbors, outstanding_requests):
    if message_type == 0:
        handle_choke_message(my_peer_id, remote_peer_id, choked_by_neighbors, file_state, outstanding_requests)
    elif message_type == 1:
        handle_unchoke_message(my_peer_id, remote_peer_id, file_state, connections, choked_by_neighbors, outstanding_requests)

    elif message_type == 2:
        handle_interested_message(my_peer_id, remote_peer_id, choke_manager)

    elif message_type == 3:
        handle_not_interested_message(my_peer_id, remote_peer_id, choke_manager)

    elif message_type == 4:
        handle_have_message(my_peer_id, remote_peer_id, payload, file_state, connections)

    elif message_type == 5:
        handle_bitfield_message(my_peer_id, remote_peer_id, payload, file_state, connections)

    elif message_type == 6:
        handle_request_message(my_peer_id, remote_peer_id, payload, file_state, choke_manager, connections, common_cfg)

    elif message_type == 7:
        handle_piece_message(my_peer_id, remote_peer_id, payload, choke_manager, file_state, connections, common_cfg, outstanding_requests, choked_by_neighbors)

    else:
        print(f"Peer {my_peer_id} got unknown message type {message_type} from peer {remote_peer_id}")


# handle one incoming DATA event from the queue
def handle_data_event(my_peer_id, event, choke_manager, file_state, connections, common_cfg, choked_by_neighbors, outstanding_requests):
    remote_peer_id = event[1]

    try:
        if len(event) >= 4:
            message_type = event[2]
            payload = event[3]
        else:
            text = event[0]
            message_type = int(text.split()[4])
            payload = event[2]
    except Exception as e:
        print(f"Peer {my_peer_id} could not parse message from peer {remote_peer_id}: {e}")
        return

    handle_protocol_message(my_peer_id, remote_peer_id, message_type, payload, choke_manager, file_state, connections, common_cfg, choked_by_neighbors, outstanding_requests)


def main():
    if len(sys.argv) != 2:
        print("usage: python peerProcess.py <peer_id>")
        return

    # get peer id from arg
    peer_id = sys.argv[1]

    # parse config files
    common_cfg = parse_common_config()
    peer_info_cfg = parse_peerinfo()

    peer = None
    prev_peers = []
    prev_peer_ids = set()

    # find this peer and all peers before it
    for p in peer_info_cfg:
        if str(p['peer_id']) == str(peer_id):
            peer = p
            break
        else:
            prev_peers.append(p)
            prev_peer_ids.add(int(p['peer_id']))

    if peer is None:
        print(f"Peer ID {peer_id} not found in PeerInfo.cfg")
        return

    ensure_local_file(peer_id, common_cfg, peer['has_file'])
    num_pieces = math.ceil(int(common_cfg["FileSize"]) / int(common_cfg["PieceSize"]))
    file_state = FileStates(num_pieces, peer['has_file'])
    bitfield_sent = set()
    choked_by_neighbors = set()
    outstanding_requests = {}

    print(f"Peer {peer_id} initialized with host {peer['host_name']} and port {peer['port_number']}.")

    incoming_queue = queue.Queue()
    connections = {}

    # start server
    listener = Server(peer['host_name'], peer['port_number'], incoming_queue, peer_id, connections)
    listener.start()

    # make choke manager
    choke_manager = ChokeManager(
        peer_id,
        lambda remote_peer_id, data: send_raw_message(remote_peer_id, data, connections)
    )
    choke_manager.set_has_complete_file(peer['has_file'])

    # register every other peer as a possible neighbor
    for p in peer_info_cfg:
        if str(p['peer_id']) != str(peer_id):
            choke_manager.add_neighbor(p['peer_id'])

    choke_manager.start()

    # connect to previous peers
    client = Client(peer_id, incoming_queue, connections)

    for prev in prev_peers:
        try:
            client.connectToPeer(prev['host_name'], prev['port_number'], prev['peer_id'])
        except Exception as e:
            print(f"error connecting to peer {prev['peer_id']} at {prev['host_name']}:{prev['port_number']}: {e}")

    try:
        while True:
            try:
                occured = incoming_queue.get(timeout=1.0)
            except queue.Empty:
                if all_peers_complete(peer_id, peer_info_cfg, file_state):
                    break
                continue

            if len(occured) >= 1 and isinstance(occured[0], str) and occured[0].startswith("received message of type"):
                handle_data_event(peer_id, occured, choke_manager, file_state, connections, common_cfg, choked_by_neighbors, outstanding_requests)
            else:
                handle_system_event(peer_id, occured, file_state, connections, prev_peer_ids, bitfield_sent)

            if all_peers_complete(peer_id, peer_info_cfg, file_state):
                print(f"Peer {peer_id} sees that all peers have completed the file")
                break
    except KeyboardInterrupt:
        print("Shutting down peer...")

    finally:
        choke_manager.stop()
        listener.stop()

        for remote_peer_id in list(connections.keys()):
            try:
                connections[remote_peer_id].close()
            except Exception:
                pass


if __name__ == "__main__":
    main()